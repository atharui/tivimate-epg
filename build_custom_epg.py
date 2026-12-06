#!/usr/bin/env python3
"""Build a targeted XMLTV guide from independently published programme data.

Run in directory containing Channels_US_Europe_Arabic.csv.
No subscription credentials, stream URLs or private IPTV APIs are used.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import concurrent.futures
import csv
import difflib
import gzip
import hashlib
import json
import io
import os
from pathlib import Path
import re
import shutil
import time
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from epg_schedule import ScheduleReview, read_schedules, id_feed_variant
from epg_identity import (feed_variant_risk, id_label_mismatch,
                          provider_id_collisions, reason_for_row, explicit_feed_variant)

BASE='https://epgshare01.online/epgshare01/'
EU_SOURCES={
  'AL':['AL1'],'AT':['AT1'],'BA':['BA1'],'BE':['BE2'],'BG':['BG1'],
  'CH':['CH1'],'CR':['HR1'],'CZ':['CZ1'],'DE':['DE1','DE_SKY','DE_MAGENTA','DE_ORG'],'DK':['DK1'],'ES':['ES1','ES_ORG'],
  'FI':['FI1'],'FR':['FR1','FR_ORG'],'GR':['GR1'],'HU':['HU1'],'IT':['IT1','IT_ORG'],'MK':['RS1'],
  'NL':['NL1'],'NO':['NO1'],'PL':['PL1'],'PT':['PT1'],'RO':['RO1','RO2'],
  'SE':['SE1'],'SK':['SK1'],'SR':['RS1'],'TR':['TR1','TR3'],'UA':['UA1'],
  'UK':['UK1','GB_ORG'],'BH':['BA1'],'ARM':['AM1'],'CRN':['ME_ORG'],'EN':['UK1'],
  'RU':['RU_ORG'],
}
AR_SOURCES=['AE1','BEIN1','ALJAZEERA1','SA2','SA1','EG1','BEIN_WEB','AE_ORG','EG_ORG','LB_ORG','ARABIC_GUIDE']
US_SOURCES=['US2','US_LOCALS1','US_SPORTS1','PEACOCK1','US_ORG','PLEX1','RAKUTEN1','DISTROTV1']
# Published on the EPGShare index; supplemental, not independent corroboration.
US_SUPPLEMENTAL=['AMCCHANNELS1','FANDUEL1']
# Extra source lists are only requested if categories in user's CSV need them.
SPECIAL_URLS={'RU_ORG':'https://iptv-epg.org/files/epg-ru.xml.gz',
              'ME_ORG':'https://iptv-epg.org/files/epg-me.xml.gz',
              'US_ORG':'https://iptv-epg.org/files/epg-us.xml.gz',
              'GB_ORG':'https://iptv-epg.org/files/epg-gb.xml.gz',
              'DE_ORG':'https://iptv-epg.org/files/epg-de.xml.gz',
              'FR_ORG':'https://iptv-epg.org/files/epg-fr.xml.gz',
              'IT_ORG':'https://iptv-epg.org/files/epg-it.xml.gz',
              'ES_ORG':'https://iptv-epg.org/files/epg-es.xml.gz',
              'BEIN_WEB':'https://m3u-edit.com/epg-source.php?file=bein.com.xml',
              'DE_SKY':'https://m3u-edit.com/epg-source.php?file=germany_sky.de.xml',
              'DE_MAGENTA':'https://m3u-edit.com/epg-source.php?file=germany_web.magentatv.de.xml',
              'AM1':'https://iptv-epg.org/files/epg-am.xml.gz',
              'AE_ORG':'https://iptv-epg.org/files/epg-ae.xml.gz',
              'EG_ORG':'https://iptv-epg.org/files/epg-eg.xml.gz',
              'LB_ORG':'https://iptv-epg.org/files/epg-lb.xml.gz',
              'ARABIC_GUIDE':'https://raw.githubusercontent.com/GhalebAldoboni/EPG-Guide/master/ArabicEPG.xml',
              'AL_ORG':'https://iptv-epg.org/files/epg-al.xml.gz',
              'AT_ORG':'https://iptv-epg.org/files/epg-at.xml.gz',
              'BE_ORG':'https://iptv-epg.org/files/epg-be.xml.gz',
              'NL_ORG':'https://iptv-epg.org/files/epg-nl.xml.gz',
              'PL_ORG':'https://iptv-epg.org/files/epg-pl.xml.gz',
              'RO_ORG':'https://iptv-epg.org/files/epg-ro.xml.gz',
              'SE_ORG':'https://iptv-epg.org/files/epg-se.xml.gz',
              'TR_ORG':'https://iptv-epg.org/files/epg-tr.xml.gz',
              'UA_ORG':'https://iptv-epg.org/files/epg-ua.xml.gz',
              'PT_ORG':'https://iptv-epg.org/files/epg-pt.xml.gz',
              'GR_ORG':'https://iptv-epg.org/files/epg-gr.xml.gz',
              'BA_ORG':'https://iptv-epg.org/files/epg-ba.xml.gz',
              'RS_ORG':'https://iptv-epg.org/files/epg-rs.xml.gz'}
# Additional country guides are based on the countries represented in the user's playlist.
EXTRA_EU={'AL':'AL_ORG','AT':'AT_ORG','BE':'BE_ORG','NL':'NL_ORG','PL':'PL_ORG',
          'RO':'RO_ORG','SE':'SE_ORG','TR':'TR_ORG','UA':'UA_ORG',
          'PT':'PT_ORG','GR':'GR_ORG','BA':'BA_ORG','SR':'RS_ORG'}
# Supplemental public XMLTV feeds. Only use them after checking current records.
NEW_EU={'CH':['CH_ORG'],'DK':['DK_ORG'],'FI':['FI_ORG'],'HU':['HU_ORG'],
        'NO':['NO_ORG'],'CR':['HR_ORG'],'MK':['MK_ORG'],
        'DE':['DE_PW'],'FR':['FR_PW'],'UK':['GB_PW'],'RU':['RU_PW']}
for code in ('CH','DK','FI','HU','NO','HR','MK'):
    SPECIAL_URLS[code+'_ORG']='https://iptv-epg.org/files/epg-'+code.lower()+'.xml.gz'
for code in ('DE','FR','GB','RU','US'):
    SPECIAL_URLS[code+'_PW']='https://epg.pw/xmltv/epg_'+code+'.xml.gz'
SPECIAL_URLS['ARABIC_IIMNM']='https://raw.githubusercontent.com/iimnm/arabic-epg/output/guide.xml.gz'
NEW_SOURCES={s for values in NEW_EU.values() for s in values}|{'US_PW','ARABIC_IIMNM'}|set(US_SUPPLEMENTAL)
HTTP_HEADERS={'User-Agent':'Mozilla/5.0 (compatible; LocalTVGuideBuilder/2.0)', 'Accept':'*/*'}
REMOVE_TOKENS={'hd','fhd','uhd','4k','8k','sd','hevc','h265','h264','3840','1080','720','50fps','60fps',
               'iptv','live','tv','channel','stream','en','vip','ultra','raw'}
IGNORE_FUZZY={'abc','nbc','cbs','fox','the','one','itv','be','sports','sky','ppv','event','now','4k','1','2'}

def normalize(s):
    s=(s or '').strip()
    s=unicodedata.normalize('NFKD',s)
    s=''.join(c for c in s if not unicodedata.combining(c))
    s=re.sub(r'^[A-Z]{2,5}\s*:\s*','',s.strip(),flags=re.I)
    s=re.sub(r'\b(?:US|UK|DE|FR|ES|IT|AR|TR|NL|BE|RO|PL|AT|SE|NO|DK|RU|SA|HD|FHD|UHD|4K|8K|1080P|720P|HEVC|H265|H264|50FPS|60FPS)\s*[:|]\s*',' ',s,flags=re.I)
    s=re.sub(r'\s*(?:◉|⚽|♦|♬|\[MULTI AUDIO\])\s*',' ',s,flags=re.I)
    s=s.replace('&',' and ')
    s=re.sub(r'\+\s*(\d+)\b',r' plus \1 ',s)
    s=re.sub(r'(?i)\b(?:4K|8K|2160P|1080P|720P|50FPS|60FPS)\b',' ',s)
    s=re.sub(r'(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])',' ',s)
    s=re.sub(r'[^\w\u0600-\u06ff]+',' ',s.lower())
    words=[w for w in s.split() if w not in REMOVE_TOKENS]
    # Singular/plural spelling and common official broadcaster spacing.
    words=['sport' if w=='sports' else w for w in words]
    return ' '.join(words)

def epg_id_as_name(s):
    # Most EPGShare IDs encode a human-readable display name, before the country suffix.
    stem,sep,variant=s.partition('@')
    name=stem.rsplit('.',1)[0].replace('.', ' ')
    if sep and not re.fullmatch(r'(?:SD|HD|FHD|UHD|4K)',variant,re.I):
        name+=' '+variant
    return normalize(name)

def name_variants(s):
    """Use independently visible Latin and Arabic channel names, never stream metadata."""
    parts=(s or '').split('◉')
    result=[]
    for part in parts:
        n=normalize(part)
        if n and n not in result:result.append(n)
    # Common broadcaster spellings; safe only when exact after normalization.
    for n in list(result):
        for a,b in [('aljazeera','al jazeera'),('al arabiya','alarabiya'),
                    ('abu dhabi','abudhabi'),('al jazira','al jazeera'),
                    ('bein','be in')]:
            if a in n:
                alias=n.replace(a,b)
                if alias not in result:result.append(alias)
    return result

def select_identical_station(row,candidates):
    """Resolve same-channel/HD aliases across providers without guessing US local affiliates."""
    candidates=list(dict.fromkeys(candidates))
    name=row['ChannelName']
    sigs=callsign(name) if row['Region']=='USA' else set()
    # Even a single source candidate can be the wrong local affiliate.
    if sigs:
        candidates=[c for c in candidates if not callsign(c[1]) or callsign(c[1]) & sigs]
    if not candidates:return None
    if len(candidates)==1:return candidates[0]
    # Distinct US callsigns are different stations with different schedules.
    if row['Region']=='USA':
        if sigs:
            subset=[c for c in candidates if callsign(c[1]) & sigs]
            if subset:candidates=subset
        else:
            sigs_in_sources={frozenset(callsign(c[1])) for c in candidates if callsign(c[1])}
            if len(sigs_in_sources)>1:return None
    if len(candidates)==1:return candidates[0]
    rank={source:i for i,source in enumerate(country_sources(row))}
    # Keep formerly preferred sources first; do not override an existing match.
    candidates.sort(key=lambda c:(rank.get(c[0],999),
        0 if ('HD' in name.upper() and re.search(r'\bhd\b',c[1],re.I)) else 1,
        len(c[1]),c[1]))
    best=candidates[0]
    # Inside the preferred source, genuinely different names/feeds remain ambiguous.
    same_source=[c for c in candidates if c[0]==best[0]]
    roots={normalize(epg_id_as_name(c[1])) for c in same_source}
    return best if len(roots)<=1 else None

def callsign(s):
    # Local US affiliates: station callsign distinguishes cities and time zones.
    return {x for x in re.findall(r'\b[WK][A-Z]{2,4}\b',(s or '').upper()) if x not in {'WEST','KIDS','WIDE'}}

def urlopen(url,timeout=40):
    return urllib.request.urlopen(urllib.request.Request(url,headers=HTTP_HEADERS),timeout=timeout)

def fetch_binary(url,dest):
    dest=Path(dest);dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists() and dest.stat().st_size>50 and (time.time()-dest.stat().st_mtime)<12*3600:
        return dest
    tmp=dest.with_suffix(dest.suffix+'.partial')
    try:
        with urlopen(url,60) as src,open(tmp,'wb') as out:
            shutil.copyfileobj(src,out,1024*256)
        if tmp.stat().st_size<100: raise IOError('Downloaded file unexpectedly small')
        tmp.replace(dest)
    finally:
        if tmp.exists():tmp.unlink()
    return dest

def xml_open(path):
    with open(path,'rb') as r:
        zipped=r.read(2)==b'\x1f\x8b'
    return gzip.open(path,'rb') if zipped else open(path,'rb')

def read_xml_index(path,header_only=False):
    result=[]
    with xml_open(path) as fh:
        context=ET.iterparse(fh,events=('start','end'))
        root=None
        for event,elem in context:
            if root is None and event=='start':root=elem
            if header_only and event=='start' and elem.tag=='programme' and result:break
            if event=='end' and elem.tag=='channel':
                id_=elem.get('id','')
                names=[x.text for x in elem.findall('display-name') if x.text]
                if id_:result.append((id_,names))
                elem.clear()
                if root is not None:root.clear()
            elif event=='end' and elem.tag=='programme':
                elem.clear()
                if root is not None:root.clear()
    return result

def index_one(source,cache):
    try:
        if source in SPECIAL_URLS:
            xmlfile=fetch_binary(SPECIAL_URLS[source],cache/(source+'.xml.gz'))
            return source,read_xml_index(xmlfile),None
        url=BASE+'epg_ripper_'+source+'.txt'
        file=fetch_binary(url,cache/(source+'.txt'))
        contents=file.read_text(encoding='utf-8-sig',errors='replace')
        ids=[line.strip() for line in contents.splitlines() if line.strip() and not line.startswith('--') and not re.fullmatch(r'\d{10,14}',line.strip())]
        return source,[(x,[epg_id_as_name(x)]) for x in ids],None
    except Exception as ex:
        # A failed text index does not necessarily mean the programme feed is down.
        if source not in SPECIAL_URLS:
            try:
                xmlfile=fetch_binary(BASE+'epg_ripper_'+source+'.xml.gz',cache/(source+'.xml.gz'))
                entries=read_xml_index(xmlfile)
                if entries:return source,entries,None
            except Exception:pass
        return source,[],str(ex)

def country_sources(row):
    region=row['Region'];code=row['CountryCode']
    if region=='USA':return US_SOURCES+['US_PW']+US_SUPPLEMENTAL
    if region=='EUROPE':
        found=list(EU_SOURCES.get(code,['UK1']))
        extra=EXTRA_EU.get(code)
        if extra and extra not in found:found.append(extra)
        return found+NEW_EU.get(code,[])
    if region=='ARABIC':return AR_SOURCES+['ARABIC_IIMNM']
    return []

def index_by_name(catalog):
    by_exact=defaultdict(list);by_norm=defaultdict(list);by_first=defaultdict(list);by_call=defaultdict(list)
    for source,entries in catalog.items():
        for id_,names in entries:
            obj=(source,id_)
            by_exact[id_.lower()].append(obj)
            for name in list(names)+[epg_id_as_name(id_)]:
                for n in name_variants(name):
                    if not n:continue
                    if obj not in by_norm[n]:by_norm[n].append(obj)
                    first=n.split()[0]
                    if obj not in by_first[first]:by_first[first].append(obj)
                for sig in callsign(id_+' '+name):
                    if obj not in by_call[sig]:by_call[sig].append(obj)
    return by_exact,by_norm,by_first,by_call

def provider_id_mismatch(row):
    """Known unsafe provider mapping: different beIN station number/type in tvg-id."""
    cid=(row.get('EPGChannelID') or '').strip().lower()
    name=(row.get('ChannelName') or '').upper()
    if not cid:return False
    num=re.search(r'BEIN\s+SPORTS?\s+XTRA\s*(\d+)\b',name)
    ref=re.search(r'beinsportsxtra(\d+)',cid)
    if num and ref and num.group(1)!=ref.group(1):return True
    if re.search(r'\bBEIN\s+SPORTS?\s+\d+\b',name) and 'beinseries' in cid:return True
    return False


def pick_match(row,idx):
    exact,by_norm,by_first,by_call=idx
    allowed=set(country_sources(row))
    eid=(row['EPGChannelID'] or '').strip().lower()
    if eid:
        requested_variant=explicit_feed_variant(row['ChannelName'])
        same=[c for c in exact.get(eid,[]) if c[0] in allowed and
              (not requested_variant or id_feed_variant(c[1])==requested_variant)]
        if same:
            chosen=select_identical_station(row,same)
            if chosen:return chosen, 'EXACT_ID'
    variants=name_variants(row['ChannelName'])
    for n in variants:
        same=[c for c in by_norm.get(n,[]) if c[0] in allowed and
              (not explicit_feed_variant(row['ChannelName']) or id_feed_variant(c[1])==explicit_feed_variant(row['ChannelName']))]
        if same:
            chosen=select_identical_station(row,same)
            if chosen:return chosen, 'EXACT_NAME'
    if row['Region']=='USA':
        signatures=callsign(row['ChannelName'])
        if signatures:
            # A unique American station callsign is much safer than a network label.
            matches=set()
            for sig in signatures:
                matches.update(c for c in by_call.get(sig,[]) if c[0] in allowed)
            chosen=select_identical_station(row,[c for c in matches if not explicit_feed_variant(row['ChannelName']) or id_feed_variant(c[1])==explicit_feed_variant(row['ChannelName'])])
            if chosen and callsign(chosen[1]) & signatures:
                return chosen,'US_CALLSIGN'
    if not variants:return None,'NO_SAFE_MATCH'
    for n in variants:
        if len(n)<4:continue
        tokens=n.split()
        if not tokens or (len(tokens)==1 and tokens[0] in IGNORE_FUZZY):continue
        choices=[c for c in by_first.get(tokens[0],[]) if c[0] in allowed and
                 (not explicit_feed_variant(row['ChannelName']) or id_feed_variant(c[1])==explicit_feed_variant(row['ChannelName']))]
        if not choices or len(choices)>100:continue
        scores=[]
        for source,cid in choices:
            cn=epg_id_as_name(cid)
            score=difflib.SequenceMatcher(None,n,cn).ratio()
            if score>=.96:scores.append((score,(source,cid)))
        if not scores:continue
        scores.sort(key=lambda x:x[0],reverse=True)
        top=[c for score,c in scores if scores[0][0]-score<=.015]
        chosen=select_identical_station(row,top)
        if chosen and (len(scores)==len(top) or scores[0][0]-scores[len(top)][0]>=.07):
            return chosen,'HIGH_CONFIDENCE_NAME'
    return None,'NO_SAFE_MATCH'

def output_id(row,matched):
    if observed_tvland_row(row):return TVLAND_EAST_ID
    return row['EPGChannelID'].strip() or matched[1]

def write_csv(path,rows,fields):
    with open(path,'w',encoding='utf-8-sig',newline='') as out:
        w=csv.DictWriter(out,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)

def merge_guide(srcfile,source_to_ids,out,programme_counts):
    kept=0
    with xml_open(srcfile) as fh:
        context=ET.iterparse(fh,events=('start','end'))
        root=None
        for event,elem in context:
            if root is None and event=='start':root=elem
            if event!='end':continue
            if elem.tag=='programme':
                source_id=elem.get('channel','')
                ids=source_to_ids.get(source_id)
                if ids:
                    for target_id in ids:
                        elem.set('channel',target_id)
                        out.write(ET.tostring(elem,encoding='utf-8')+b'\n')
                        programme_counts[target_id]+=1;kept+=1
                elem.clear()
                if root is not None:root.clear()
            elif elem.tag=='channel':
                elem.clear()
                if root is not None:root.clear()
    return kept

def quarantine_ambiguous_ids(matched_sources,report):
    """Never choose one arbitrary source if a target ID points to different stations."""
    usages=defaultdict(set)
    for src,groups in matched_sources.items():
        for source_id,ids in groups.items():
            for final_id in ids:
                usages[final_id].add((src,source_id))
    conflicted={eid for eid,mappings in usages.items() if len(mappings)>1}
    if conflicted:
        for groups in matched_sources.values():
            for ids in groups.values():
                ids.difference_update(conflicted)
        for row in report:
            if row.get('FinalEPGID') in conflicted:
                row['MatchStatus']='UNMATCHED'
                row['MatchMethod']='CONFLICTING_SOURCE_ID'
                row['TiviMateAction']='Multiple different source schedules reuse the same EPG ID; manual verification required'
                row['FinalEPGID']=''
    return conflicted


TVLAND_EAST_ID='TV.Land.HD.us2'
TVLAND_EAST_SOURCES=(('US2',TVLAND_EAST_ID),('US_PW','465235'))

def observed_tvland_row(row):
    # User confirmed this exact playlist channel carries Eastern on 2026-12-01.
    return (row.get('Region')=='USA' and not (row.get('EPGChannelID') or '').strip()
            and ' '.join(row.get('ChannelName','').upper().split())=='USA: TV LAND HD')

def tvland_east_candidates(idx):
    return [item for item in TVLAND_EAST_SOURCES if item in idx[0].get(item[1].lower(),())]

def add_tv_land_choices(rows,catalog,matched_sources,channel_names):
    """Keep Eastern and Pacific separate; reuse the confirmed auto-linked Eastern feed.

    Both variants are independent, explicitly named EPG choices. Extra
    US_ORG guide options are included only when their IDs explicitly identify
    an east/west TV Land feed and that source is available.
    """
    tvland_rows=[r for r in rows if r.get('Region')=='USA' and
                 re.search(r'\bTV\s+LAND\b',r.get('ChannelName',''),re.I)]
    if not tvland_rows:return 0
    # The user's only TV Land stream is Eastern. Do not publish an incorrect
    # Pacific option for it. If other TV Land streams are present, keep both.
    east_only=all(observed_tvland_row(r) for r in tvland_rows)
    choices=[
        ('US2','TV.Land.HD.us2','TV Land — EASTERN (US2 source)'),
        ('US2','TV.Land.HD.(Pacific).us2','TV Land — PACIFIC (US2 source)'),
        ('US_PW','465235','TV Land — EASTERN (US_PW source)'),
        ('US_PW','465362','TV Land — PACIFIC (US_PW source)')
    ]
    for source in ('US_ORG','US_PW'):
        for entry_id,_ in catalog.get(source,[]):
            if not re.search(r'tv[. _-]*land',entry_id,re.I):
                continue
            if re.search(r'east|eastern',entry_id,re.I):
                choices.append((source,entry_id,'TV Land — EASTERN ('+source+' source)'))
            elif re.search(r'west|pacific',entry_id,re.I):
                choices.append((source,entry_id,'TV Land — PACIFIC ('+source+' source)'))
    count=0;seen_feeds=set()
    # The canonical Eastern ID may be populated by the explicitly confirmed
    # row using a fallback source. Do not attach a second source to that ID.
    if any(TVLAND_EAST_ID in ids for group in matched_sources.values() for ids in group.values()):
        label='TV Land EASTERN'
        # Some IPTV players display only the first XMLTV display-name.
        aliases=channel_names[TVLAND_EAST_ID]
        channel_names[TVLAND_EAST_ID]=[label]+[name for name in aliases if name!=label]
        seen_feeds.add('EASTERN');count=1
    for source,entry_id,label in choices:
        if not any(x==entry_id for x,_ in catalog.get(source,[])):
            continue
        feed='PACIFIC' if 'PACIFIC' in label else 'EASTERN'
        if feed in seen_feeds or (east_only and feed=='PACIFIC'):continue
        seen_feeds.add(feed)
        target_id=TVLAND_EAST_ID if east_only and feed=='EASTERN' else entry_id
        matched_sources[source][entry_id].add(target_id)
        if east_only and feed=='EASTERN':
            aliases=channel_names[target_id]
            channel_names[target_id]=['TV Land EASTERN']+[n for n in aliases if n!='TV Land EASTERN']
            for row in tvland_rows:
                if row['ChannelName'] not in channel_names[target_id]:
                    channel_names[target_id].append(row['ChannelName'])
        elif label not in channel_names[target_id]:
            channel_names[target_id].append(label)
        count+=1
    return count


COMEDY_UK_SOURCES=('UK1','GB_ORG','GB_PW')
COMEDY_US_SOURCES=('US2','US_ORG','US_PW')

def observed_comedy_row(row):
    return (row.get('Region')=='USA' and
            row.get('EPGChannelID','').strip().casefold()=='comedycentral.us' and
            normalize(row.get('ChannelName',''))=='comedy central')

def comedy_uk_candidates(idx):
    """Use the last user-observed UK feed provisionally; never substitute US."""
    hits=set(idx[0].get('comedycentral.uk',()))
    for name in ('comedy central','comedycentral','uk comedy central','uk comedycentral'):
        hits.update(idx[1].get(name,()))
    return sorted((c for c in hits if c[0] in COMEDY_UK_SOURCES and not id_feed_variant(c[1])),
                  key=lambda c:(COMEDY_UK_SOURCES.index(c[0]),c[1].casefold()!='comedycentral.uk',c[1]))

def exact_shift_candidates(row,idx):
    variant=explicit_feed_variant(row['ChannelName'])
    if not variant or variant=='DELAYED':return []
    allowed=set(country_sources(row))
    hits={c for name in name_variants(row['ChannelName']) for c in idx[1].get(name,())
          if c[0] in allowed and id_feed_variant(c[1])==variant}
    return sorted(hits)

def catalog_id_conflict(row,idx):
    """Block a provider ID if one source explicitly identifies two distinct stations."""
    eid=(row.get('EPGChannelID') or '').strip().casefold()
    if not eid:return False
    allowed=set(country_sources(row))
    identified={c for c in idx[0].get(eid,[]) if c[0] in allowed}
    named={c for n in name_variants(row['ChannelName'])
           for c in idx[1].get(n,[]) if c[0] in allowed}
    if not identified or not named or identified & named:return False
    # Same-source distinct named stations are stronger evidence than a
    # cross-source alias absence. Numeric IDs do not provide readable identity.
    for a in identified:
        if not re.search(r'[A-Za-z]{3}',a[1].split('.')[0]):continue
        for b in named:
            if a[0]==b[0] and normalize(epg_id_as_name(a[1]))!=normalize(epg_id_as_name(b[1])):
                return True
    return False


def safe_match(row, idx):
    """Recover exact identified feeds; keep uncertain regional alternatives separate."""
    if observed_tvland_row(row):
        hits=tvland_east_candidates(idx)
        return (hits[0],'OBSERVED_TVLAND_EAST_FEED') if hits else (None,'TVLAND_EAST_SOURCE_UNAVAILABLE')
    if observed_comedy_row(row):
        hits=comedy_uk_candidates(idx)
        return (hits[0],'OBSERVED_UK_COMEDY_CENTRAL_FEED') if hits else (None,'UK_COMEDY_CENTRAL_SOURCE_UNAVAILABLE')
    risk=feed_variant_risk(row)
    if risk=='TIMESHIFT_FEED_NEEDS_VERIFICATION':
        chosen=select_identical_station(row,exact_shift_candidates(row,idx))
        if chosen:return chosen,'EXACT_SHIFTED_FEED'
    if risk:return None,risk
    label_variant=explicit_feed_variant(row['ChannelName'])
    provider_variant=id_feed_variant(row.get('EPGChannelID',''))
    if label_variant and provider_variant and label_variant!=provider_variant:
        return None,'PROVIDER_ID_WRONG_STATION'
    if id_label_mismatch(row) or provider_id_mismatch(row) or catalog_id_conflict(row,idx):
        return None,'PROVIDER_ID_WRONG_STATION'
    return pick_match(row,idx)


def available_guide_candidates(row,idx):
    """Non-secret metadata audit across every configured guide index."""
    by_id,by_norm,_,by_call=idx
    allowed=set(country_sources(row))
    hits=set()
    eid=(row.get('EPGChannelID') or '').strip().lower()
    for s,c in by_id.get(eid,[]):
        if s in allowed:hits.add((s,c))
    for name in name_variants(row.get('ChannelName','')):
        for s,c in by_norm.get(name,[]):
            if s in allowed:hits.add((s,c))
    if row.get('Region')=='USA':
        for sig in callsign(row.get('ChannelName','')):
            for s,c in by_call.get(sig,[]):
                if s in allowed:hits.add((s,c))
    return sorted(hits)



def is_unverified_nfl_fox_feed(row):
    """An NFL-team-labelled stream is NOT proven to be the affiliate's 24/7 feed.

    Previously KTXL/WBFF/WTTG local schedules were automatically assigned to
    the Rams/Redskins team-labelled streams, producing unrelated programmes.
    Preserve separate station guides for manual use only after live verification.
    """
    if row.get('Region')!='USA':
        return False
    name=row.get('ChannelName','')
    if not re.search(r'NFL\s+TEAMS?\s*:',name,re.I):
        return False
    return bool(re.search(
        r'FOX\s+(?:RAMS\s*\(KTXL\)|REDSKINS\s*\((?:WBFF|WTTG)\))',
        name,re.I))


def add_nfl_fox_local_station_options(catalog, matched_sources, channel_names):
    """Make full local affiliate guides selectable, never auto-map NFL team feeds."""
    choices={
        'KTXL-DT.us_locals1':'FOX 40 KTXL Sacramento — complete local station',
        'WBFF-DT.us_locals1':'FOX 45 WBFF Baltimore — complete local station',
        'WTTG-DT.us_locals1':'FOX 5 WTTG Washington — complete local station',
    }
    indexed={id_ for id_,_ in catalog.get('US_LOCALS1',[])}
    added=0
    for id_,label in choices.items():
        if id_ not in indexed:
            continue
        matched_sources['US_LOCALS1'][id_].add(id_)
        if label not in channel_names[id_]:
            channel_names[id_].append(label)
        added+=1
    return added


def expanded_name_keys(label):
    """Formatting aliases only, keeping channel numbers, plus signs and feed words."""
    result=[]
    for part in (label or '').split('◉'):
        part=re.sub(r'^\s*(?:VIP|JOYN|TIVFIY)\s+(?:DE|AT|UK|ES|SE|FR|IT|NL|US|USA)\s*:\s*','',part,flags=re.I)
        part=re.sub(r'^\s*4K\s*:\s*','',part,flags=re.I)
        # R/T is a provider encoding postfix only following an explicit quality indicator.
        part=re.sub(r'\b(4K|HD|FHD|UHD|SD)\s+[RT]\s*$',r'\1',part,flags=re.I)
        part=part.replace('＋','+').replace('+',' plus ')
        # Scope number-word aliases to the specific Al Kass network.
        part=re.sub(r'(?i)\bal\s*kass\s*(one|two|three|four|five|six|seven|eight)\b',
                    lambda m:'Al Kass '+str(['one','two','three','four','five','six','seven','eight'].index(m[1].lower())+1),part)
        for name in name_variants(part):
            # Collapse spacing within alphabetic words, but retain digit boundaries.
            key=re.sub(r'(?<=[^\W\d_])\s+(?=[^\W\d_])','',name)
            if len(key)>=4 and key not in result:result.append(key)
    return result


def expanded_catalog_index(catalog):
    by_key=defaultdict(set);by_base_id=defaultdict(set)
    for source,entries in catalog.items():
        for cid,names in entries:
            candidate=(source,cid)
            for name in list(names)+[epg_id_as_name(cid)]:
                for key in expanded_name_keys(name):by_key[key].add(candidate)
            # iptv-org IDs carry an explicit quality suffix; do not strip regional/language suffixes.
            base=re.sub(r'@(?:SD|HD|FHD|UHD|4K)$','',cid,flags=re.I)
            if base!=cid:by_base_id[base.casefold()].add(candidate)
    return by_key,by_base_id


def expanded_candidates(row,expanded):
    allowed=set(country_sources(row))
    by_key,by_base_id=expanded
    eid=(row.get('EPGChannelID') or '').strip().casefold()
    candidates=set(c for c in by_base_id.get(eid,()) if c[0] in allowed)
    label=row['ChannelName']
    # Platform labels may denote exclusive streaming feeds; use regular aliases
    # for VIP/quality only, not JOYN or Tivify for automatic assignments.
    if re.match(r'^\s*(?:JOYN|TIVFIY)\b',label,re.I):return sorted(candidates)
    # Stop at the first distinctive language/name key, not generic translated tags.
    for key in expanded_name_keys(label):
        if key in {'news','sport','sports','movie','movies','kids','cinema','drama','comedy','اخبار','الاخبار','رياضة','اطفال','سينما','دراما','كوميديا'}:continue
        hits={c for c in by_key.get(key,()) if c[0] in allowed}
        if hits:
            candidates.update(hits)
            break
    return sorted(candidates)


def enrich_source_index(source,entries,cache):
    """Use XML display names, not just the textual IDs advertised by EPGShare."""
    if source in SPECIAL_URLS:return source,entries,None
    try:
        file=fetch_binary(BASE+'epg_ripper_'+source+'.xml.gz',cache/(source+'.xml.gz'))
        actual=read_xml_index(file,header_only=True)
        if not actual:raise ValueError('No XMLTV channels in source')
        old=dict(entries)
        return source,[(cid,list(dict.fromkeys(list(old.get(cid,[]))+names))) for cid,names in actual],None
    except Exception as ex:
        return source,entries,str(ex)


def select_expanded_match(row,expanded,idx):
    candidates=expanded_candidates(row,expanded)
    # Do not use exact-ID aliases to override a visibly different feed.
    label_variant=explicit_feed_variant(row['ChannelName'])
    candidates=[c for c in candidates if id_feed_variant(c[1])==label_variant]
    return select_identical_station(row,candidates)


def comparable_candidates(row,idx,preferred):
    """Exact metadata candidates only; keep explicit feed variants distinct."""
    if observed_tvland_row(row):return tvland_east_candidates(idx)
    if observed_comedy_row(row):return comedy_uk_candidates(idx)
    if preferred and explicit_feed_variant(row['ChannelName']) and not row.get('EPGChannelID'):
        return exact_shift_candidates(row,idx)
    candidates=available_guide_candidates(row,idx)
    if preferred and preferred not in candidates:candidates.append(preferred)
    # Remove the country prefix before interpreting ET/PT as regional feed labels.
    label_variant=explicit_feed_variant(row['ChannelName'])
    base_variant=label_variant or (id_feed_variant(preferred[1]) if preferred else '')
    rank={s:i for i,s in enumerate(country_sources(row))}
    eid=(row.get('EPGChannelID') or '').strip().casefold()
    candidates=[c for c in candidates if id_feed_variant(c[1])==base_variant]
    return sorted(candidates,key=lambda c:(c[1].casefold()!=eid,rank.get(c[0],999),c))


def may_retain_preferred(row,idx,preferred,reason,candidates):
    """Retain a previously eligible strong identity, not a demonstrable wrong feed."""
    if preferred not in candidates or reason not in ('EXACT_ID','EXACT_NAME','US_CALLSIGN','OBSERVED_UK_COMEDY_CENTRAL_FEED','OBSERVED_TVLAND_EAST_FEED','EXACT_SHIFTED_FEED'):
        return False
    # An exact ID that points elsewhere than the channel's exact name is suspect.
    if reason=='EXACT_ID':
        allowed=set(country_sources(row))
        by_name={c for name in name_variants(row['ChannelName'])
                 for c in idx[1].get(name,[]) if c[0] in allowed}
        if by_name and preferred not in by_name:
            return False
    return True


def add_review_choices(candidates,matched_sources,channel_names,review):
    """Expose disputed source schedules as separate manual IDs, never mix listings."""
    ids=[]
    for source,cid in sorted(set(candidates)):
        if not review.usable((source,cid)):continue
        key=hashlib.sha256((source+'\0'+cid).encode()).hexdigest()[:20]
        manual_id='manual.review.'+key
        matched_sources[source][cid].add(manual_id)
        label=f'{cid} — {source} (manual review)'
        if label not in channel_names[manual_id]:channel_names[manual_id].append(label)
        ids.append(manual_id)
    return ids


def family_key(label):
    """Diagnostic grouping, never an automatic identity rule."""
    n=normalize(label)
    n=re.sub(r'\b(?:eastern|western|pacific|east|west|et|pt|plus \d+)\b','',n).strip()
    return re.sub(r'\s+','',n)


def variant_candidates(row,idx):
    base=family_key(row['ChannelName'])
    if not base:return []
    # Global exact name/explicit variant lookup; foreign feeds are audit-only.
    return idx.get(base,[])


def download_schedule_source(source,wanted,cache,now):
    try:
        url=SPECIAL_URLS.get(source,BASE+'epg_ripper_'+source+'.xml.gz')
        file=fetch_binary(url,cache/(source+'.xml.gz'))
        schedules=read_schedules(file,wanted,now)
        return source,schedules,None
    except Exception as ex:
        return source,{},str(ex)


def schedule_preflight(rows,cat,idx,cache,now,primary_idx=None):
    groups=defaultdict(set);wanted=defaultdict(set);plans=[]
    expanded=expanded_catalog_index(cat)
    primary_idx=primary_idx or idx
    for source,entries in cat.items():
        for cid,names in entries:
            for name in names+[cid.rsplit('.',1)[0].replace('.',' ')]:
                key=family_key(name)
                if key:groups[key].add((source,cid))
    for row in rows:
        preferred,reason=safe_match(row,primary_idx)
        if preferred and not (observed_tvland_row(row) or observed_comedy_row(row)) and catalog_id_conflict(row,idx):
            preferred,reason=None,'PROVIDER_ID_WRONG_STATION'
        # Only recover ordinary unmatched channels; known wrong IDs, event feeds,
        # and ambiguous regional streams remain blocked.
        if preferred is None and reason in ('NO_SAFE_MATCH','UK_COMEDY_CENTRAL_SOURCE_UNAVAILABLE','TVLAND_EAST_SOURCE_UNAVAILABLE','TIMESHIFT_FEED_NEEDS_VERIFICATION'):
            found,method=safe_match(row,idx)
            if found and method in ('EXACT_ID','EXACT_NAME','US_CALLSIGN','OBSERVED_UK_COMEDY_CENTRAL_FEED','OBSERVED_TVLAND_EAST_FEED','EXACT_SHIFTED_FEED'):
                preferred,reason=found,method if method in ('OBSERVED_UK_COMEDY_CENTRAL_FEED','OBSERVED_TVLAND_EAST_FEED','EXACT_SHIFTED_FEED') else 'RECOVERED_XML_'+method
            elif reason=='NO_SAFE_MATCH':
                found=select_expanded_match(row,expanded,idx)
                if found:preferred,reason=found,'RECOVERED_FORMAT_ALIAS'
        candidates=comparable_candidates(row,idx,preferred)
        extra=[] if observed_tvland_row(row) or observed_comedy_row(row) or (reason=='EXACT_SHIFTED_FEED') else expanded_candidates(row,expanded)
        if preferred:
            base=id_feed_variant(preferred[1])
            # Additional aliases are available for ordinary fallback but cannot
            # override a known explicit east/west/plus identity.
            candidates=list(dict.fromkeys(candidates+[c for c in extra if id_feed_variant(c[1])==base]))
        else:
            # Exact metadata evidence for manual regional/mismatched-ID review only.
            candidates=list(dict.fromkeys(candidates+extra))
        diagnostic=sorted(set(variant_candidates(row,groups))|set(candidates)|(
            {c for sig in callsign(row['ChannelName']) for c in idx[3].get(sig,())
             if c[0] in country_sources(row) and callsign(c[1]) & callsign(row['ChannelName'])}
            if reason=='NFL_TEAM_EVENT_FEED' else set()))
        plans.append((preferred,reason,candidates,diagnostic))
        for source,cid in diagnostic:wanted[source].add(cid)
    # Manual TV Land, Comedy Central and local NFL options must have active listings too.
    for source,entries in cat.items():
        for cid,names in entries:
            if (source=='US_PW' and cid in ('465235','465362')) or re.search(r'tv[. _-]*land|comedy[. _-]*central|^(KTXL|WBFF|WTTG)-DT',cid,re.I):
                wanted[source].add(cid)
    schedules={};failures=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures=[pool.submit(download_schedule_source,s,ids,cache,now) for s,ids in wanted.items()]
        for future in concurrent.futures.as_completed(futures):
            source,records,err=future.result()
            if err:failures.append((source,err));print('  SCHEDULE UNAVAILABLE',source,err[:100])
            else:
                schedules.update({(source,cid):v for cid,v in records.items()})
                print('  SCHEDULE INDEX',source,len(records))
    return plans,ScheduleReview(schedules,now),failures


def add_comedy_choices(rows,cat,matched_sources,channel_names,review):
    if not any(r['Region']=='USA' and normalize(r['ChannelName'])=='comedy central' for r in rows):return 0
    choices=defaultdict(list)
    for source,entries in cat.items():
        if source not in COMEDY_US_SOURCES+COMEDY_UK_SOURCES:continue
        for cid,names in entries:
            if not any(family_key(n)=='comedycentral' for n in names+[cid.rsplit('.',1)[0].replace('.',' ')]):continue
            if not review.usable((source,cid)):continue
            label=('UK' if source in COMEDY_UK_SOURCES else 'US')+' '+(id_feed_variant(cid) or 'UNSPECIFIED')
            choices[label].append((source,cid))
    for label,candidates in sorted(choices.items()):
        source,cid=sorted(candidates,key=lambda x:(x[0] not in ('US2','UK1'),x))[0]
        manual_id='manual.comedycentral.'+label.lower().replace(' ','_')
        matched_sources[source][cid].add(manual_id)
        channel_names[manual_id].append('Comedy Central — '+label+' (manual verification)')
    return len(choices)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--input',default='Channels_US_Europe_Arabic.csv')
    ap.add_argument('--outdir',default='.')
    args=ap.parse_args()
    parent=Path(__file__).resolve().parent
    inpath=Path(args.input) if Path(args.input).is_absolute() else parent/args.input
    outdir=Path(args.outdir) if Path(args.outdir).is_absolute() else parent/args.outdir
    outdir.mkdir(parents=True,exist_ok=True);cache=outdir/'_source_cache';cache.mkdir(exist_ok=True)
    with open(inpath,encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    sources=sorted({s for row in rows for s in country_sources(row)} | (set(COMEDY_UK_SOURCES) if any(r['Region']=='USA' and normalize(r['ChannelName'])=='comedy central' for r in rows) else set()))
    print(f'Input: {len(rows):,} channels | {len(sources)} public source feeds')
    print('Fetching channel indexes (does NOT contact your IPTV subscription)...')
    cat={};errors=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for future in concurrent.futures.as_completed([pool.submit(index_one,s,cache) for s in sources]):
            src,ids,err=future.result()
            if err:errors.append((src,err));print('  UNAVAILABLE',src,err[:100]);continue
            cat[src]=ids;print('  INDEX',src,len(ids))
    if not cat:raise SystemExit('No public EPG indexes were available; nothing has been fabricated.')
    primary_idx=index_by_name({s:entries for s,entries in cat.items() if s not in NEW_SOURCES})
    print('Enriching channel identity with real XMLTV display names...')
    enriched={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for future in concurrent.futures.as_completed([pool.submit(enrich_source_index,s,entries,cache) for s,entries in cat.items()]):
            source,entries,error=future.result()
            enriched[source]=entries
            if error:print('  XML INDEX UNAVAILABLE',source,error[:100])
    cat=enriched
    idx=index_by_name(cat)
    provider_collisions=provider_id_collisions(rows)
    print(f'Identity audit: {len(provider_collisions)} provider IDs shared by distinct labels (manual review required).')
    report=[]; matched_sources=defaultdict(lambda:defaultdict(set)); counts=Counter(); conflicts=defaultdict(set)
    plans,review,schedule_failures=schedule_preflight(rows,cat,idx,cache,time.time(),primary_idx)
    evidence_rows=[]; manual_review_plans=[]
    for row,(preferred,reason,candidates,diagnostic) in zip(rows,plans):
        matched=preferred
        comparisons=[];unavailable=[];confidence=0;verdict='NOT_AUTO_ASSIGNED'
        if preferred:
            matched,verdict,confidence,comparisons,unavailable=review.resolve(preferred,candidates,retain_preferred=may_retain_preferred(row,primary_idx,preferred,reason,candidates))
            if matched and reason=='HIGH_CONFIDENCE_NAME' and confidence<80:
                matched=None;verdict='FUZZY_NAME_UNCORROBORATED';confidence=0
            if not matched:reason=verdict
            elif verdict=='SCHEDULE_CONFLICT_RETAINED':reason=verdict
            elif matched!=preferred:reason='CURRENT_SCHEDULE_FALLBACK'
        # The remaining foreign/regional alternatives are diagnostic only.
        anchor=matched or (preferred if preferred and review.usable(preferred) else next((c for c in diagnostic if review.usable(c)),None))
        other=[]
        if anchor:
            for candidate in diagnostic:
                if candidate!=anchor and (not preferred or candidate not in candidates) and review.usable(candidate):
                    other.append({'candidate':candidate,**review.pair(anchor,candidate)})
        new=dict(row)
        new.update(ScheduleEvidence=verdict,ScheduleConfidence=str(confidence),
                   ComparedSchedules=str(len(comparisons)+len(other)),
                   UnavailableCandidates=' | '.join(f'{x}:{y}' for x,y in diagnostic if not review.usable((x,y))))
        evidence_rows.append({'channel':row['ChannelName'],'region':row['Region'],
                              'anchor':anchor,'selected':matched,'verdict':verdict,'confidence':confidence,
                              'same_feed_comparisons':comparisons,'diagnostic_variants':other,
                              'unavailable_candidates':[c for c in diagnostic if not review.usable(c)]})
        risk_flags=reason_for_row(row,provider_collisions)
        if observed_tvland_row(row):risk_flags=[f for f in risk_flags if f!='TVLAND_FEED_UNSPECIFIED']
        new['RiskFlags']=';'.join(risk_flags)
        if verdict in ('SCHEDULE_CONFLICT','SCHEDULE_CONFLICT_RETAINED','FUZZY_NAME_UNCORROBORATED'):
            manual_review_plans.append((new,[c for c in candidates if c!=matched]))
        elif not matched and reason=='NFL_TEAM_EVENT_FEED':
            # Full affiliate guide is diagnostic, not an NFL game-only schedule.
            sigs=callsign(row['ChannelName'])
            exact={c for sig in sigs for c in idx[3].get(sig,()) if c[0] in country_sources(row) and callsign(c[1]) & sigs}
            manual_review_plans.append((new,sorted(exact)))
        elif not matched and reason in ('TIMESHIFT_FEED_NEEDS_VERIFICATION','REGIONAL_PROGRAMME_VARIANT','PROVIDER_ID_WRONG_STATION'):
            # Exact name only, not the known incorrect provider ID or generic national source.
            exact={c for n in name_variants(row['ChannelName']) for c in idx[1].get(n,())
                   if c[0] in country_sources(row)}
            variant=explicit_feed_variant(row['ChannelName'])
            exact={c for c in exact if id_feed_variant(c[1])==variant}
            manual_review_plans.append((new,sorted(exact)))
        candidates=available_guide_candidates(row,idx)
        new['CandidateSourceCount']=str(len({s for s,_ in candidates}))
        new['CandidateGuideCount']=str(len(candidates))
        new['CandidateExamples']=' | '.join(f'{s}:{c}' for s,c in candidates[:8])
        new['MatchStatus']='MATCHED' if matched else 'UNMATCHED'
        new['MatchMethod']=reason
        new['GuideSource']=matched[0] if matched else ''
        new['SourceGuideID']=matched[1] if matched else ''
        new['FinalEPGID']=output_id(row,preferred or matched) if matched else ''
        new['TiviMateAction']=('Automatic ID match is possible' if row['EPGChannelID'] else 'May require Assign EPG in TiviMate') if matched else 'No verified schedule; manual review needed'
        if observed_tvland_row(row):
            new['TiviMateAction']=('Eastern feed confirmed by user on 2026-12-01; assign TV Land Eastern in TiviMate once if needed, since playlist has no tvg-id.' if matched else 'Eastern feed confirmed; no usable Eastern listing. Never assign Pacific automatically.')
        elif observed_comedy_row(row):
            new['TiviMateAction']=('Provisional UK schedule restored under existing ID based on 2026-11-12 live observation; verify current broadcast and select US/UK manual alternative if changed.' if matched else 'No usable UK schedule; choose a separately named manual US/UK guide after checking live broadcast.')
        elif reason=='SCHEDULE_CONFLICT_RETAINED':
            new['TiviMateAction']='Existing strong identity retained; source schedules disagree. Compare manual alternatives before changing assignment.'
        elif reason=='SCHEDULE_CONFLICT':
            new['TiviMateAction']='Candidate sources disagree or are shifted; no automatic assignment'
        elif reason=='NO_CURRENT_SOURCE':
            new['TiviMateAction']='No current usable listing in comparable sources'
        elif reason=='PROVIDER_ID_WRONG_STATION':
            new['TiviMateAction']='Provider EPG ID contradicts channel identity; ask provider to correct tvg-id or manually Assign EPG'
        elif reason in ('NFL_TEAM_EVENT_FEED','EVENT_SCHEDULE_UNVERIFIED'):
            new['TiviMateAction']='Team/event labelled stream: schedule cannot be inferred from a broadcaster station; verify live event feed'
        elif reason=='TVLAND_FEED_UNSPECIFIED':
            new['TiviMateAction']='Generic TV Land has no east/west identity; manually select and verify an explicit Eastern or Pacific listing'
        elif reason=='REGIONAL_PROGRAMME_VARIANT':
            new['TiviMateAction']='Regional version needs a location-specific guide; generic national ID may be wrong'
        elif reason=='TIMESHIFT_FEED_NEEDS_VERIFICATION':
            new['TiviMateAction']='Time-shift variant requires a feed-specific guide; do not infer from generic name'
        elif 'SHARED_ID_DISTINCT_CHANNELS' in risk_flags:
            new['TiviMateAction']='Shared provider ID with different labels; manual broadcast verification recommended'
        report.append(new);counts[(row['Region'],new['MatchStatus'])]+=1
        if matched:
            conflicts[new['FinalEPGID']].add((matched[0],matched[1]))
            matched_sources[matched[0]][matched[1]].add(new['FinalEPGID'])
    conflict_ids=quarantine_ambiguous_ids(matched_sources,report)
    if conflict_ids:
        print(f'WARNING: {len(conflict_ids)} EPG IDs point to different sources; quarantined all conflicting mappings.')
    counts=Counter((r['Region'],r['MatchStatus']) for r in report)
    fields=list(rows[0])+['MatchStatus','MatchMethod','GuideSource','SourceGuideID','FinalEPGID','TiviMateAction',
                          'RiskFlags','CandidateSourceCount','CandidateGuideCount','CandidateExamples','ScheduleEvidence','ScheduleConfidence','ComparedSchedules','UnavailableCandidates','ManualReviewIDs']
    write_csv(outdir/'EPG_Match_Report.csv',report,fields)
    print('Match status by region:')
    for reg in ('USA','EUROPE','ARABIC'):
        print(f'  {reg}: matched={counts[(reg,"MATCHED")]:,}, unmatched={counts[(reg,"UNMATCHED")]:,}')
    # Only real programme data is written. No synthetic/fake events.
    epg=outdir/'Custom_EPG.xml.gz';programme_counts=Counter();failed_sources=list(schedule_failures)
    with gzip.open(epg,'wb',compresslevel=6) as out:
        out.write(b'<?xml version="1.0" encoding="UTF-8"?>\n<tv generator-info-name="Personal guide-merge v2">\n')
        # Distinct streams (SD/HD/4K) can share one verified schedule. Retain all
        # display-name aliases so TiviMate can find the right channel by its name.
        channel_names=defaultdict(list)
        for row in report:
            if row['MatchStatus']!='MATCHED':continue
            key=row['FinalEPGID']
            aliases=[row['ChannelName']]
            if '◉' in row['ChannelName']:
                aliases.append(row['ChannelName'].split('◉',1)[1].strip())
            for alias in aliases:
                if alias and alias not in channel_names[key] and len(channel_names[key])<48:
                    channel_names[key].append(alias)
        active_cat={src:[(cid,names) for cid,names in entries if review.usable((src,cid))] for src,entries in cat.items()}
        for row,candidates in manual_review_plans:
            row['ManualReviewIDs']=' | '.join(add_review_choices(candidates,matched_sources,channel_names,review))
            if row['ManualReviewIDs']:
                row['TiviMateAction']+='; current separate guide options are published for manual assignment.'
        tv_land_choices=add_tv_land_choices(rows,active_cat,matched_sources,channel_names)
        comedy_options=add_comedy_choices(rows,active_cat,matched_sources,channel_names,review)
        print(f'  TV LAND: confirmed Eastern pairing, {tv_land_choices} explicitly named verified-source choices')
        nfl_options=add_nfl_fox_local_station_options(active_cat,matched_sources,channel_names)
        print(f'  NFL FOX: quarantined unverified Rams/Redskins team stream EPG; {nfl_options} separate full-station guides offered for manual verification')
        for id_,names in channel_names.items():
            elem=ET.Element('channel',id=id_)
            for name in names:ET.SubElement(elem,'display-name').text=name
            out.write(ET.tostring(elem,encoding='utf-8')+b'\n')
        for src,groups in matched_sources.items():
            if not any(groups.values()):continue
            try:
                srcfile=cache/(src+'.xml.gz')
                n=merge_guide(srcfile,groups,out,programme_counts)
                print(f'  PROGRAMMES {src}: {n:,}')
            except Exception as ex:
                failed_sources.append((src,str(ex)));print(f'  FAILED programme download {src}: {ex}')
        out.write(b'</tv>\n')
    for row in report:
        row['AvailableProgrammes']=str(programme_counts[row['FinalEPGID']]) if row['FinalEPGID'] else '0'
        if row['FinalEPGID'] and not programme_counts[row['FinalEPGID']]:row['MatchStatus']='NO_CURRENT_PROGRAMMES'
    write_csv(outdir/'EPG_Match_Report.csv',report,fields+['AvailableProgrammes'])
    # Public report contains guide metadata only, never IPTV provider stream IDs.
    public_fields=['ChannelName','Region','CountryCode','EPGChannelID','MatchStatus','MatchMethod',
                   'GuideSource','SourceGuideID','FinalEPGID','AvailableProgrammes',
                   'RiskFlags','CandidateSourceCount','CandidateGuideCount','CandidateExamples','TiviMateAction',
                   'ScheduleEvidence','ScheduleConfidence','ComparedSchedules','UnavailableCandidates','ManualReviewIDs']
    write_csv(outdir/'EPG_Public_Review.csv',report,public_fields)
    for evidence,row in zip(evidence_rows,report):
        evidence['final_id']=row['FinalEPGID']
        evidence['final_status']=row['MatchStatus']
        evidence['final_method']=row['MatchMethod']
        evidence['manual_review_ids']=row.get('ManualReviewIDs','')
    (outdir/'EPG_Schedule_Evidence.json').write_text(json.dumps(evidence_rows,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    status={'configured_sources':len(sources),'downloaded_indexes':len(cat),
            'source_index_sizes':{k:len(v) for k,v in sorted(cat.items())},
            'failed_index_sources':[s for s,_ in errors],
            'failed_programme_sources':[s for s,_ in failed_sources],
            'provider_id_collision_groups':len(provider_collisions),
            'risk_flags':dict(Counter(flag for r in report for flag in r.get('RiskFlags','').split(';') if flag)),
            'manual_tv_land_variants':tv_land_choices,
            'manual_comedy_central_variants':comedy_options,
            'schedule_verdicts':dict(Counter(r['ScheduleEvidence'] for r in report)),
            'schedule_pairs_compared':len(review.pairs),
            'note':'Source availability and metadata consistency are NOT independent verification of live-stream programmes.'}
    (outdir/'EPG_Source_Status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8')
    with open(outdir/'EPG_Summary.txt','w',encoding='utf-8') as f:
        f.write('EPG build — verified public source data only\n')
        f.write(f'Input channels: {len(rows)}\n')
        for region in ('USA','EUROPE','ARABIC'):
            group=[r for r in report if r['Region']==region]
            actual=sum(int(r['AvailableProgrammes'])>0 for r in group)
            f.write(f'{region}: total {len(group)}; with actual programme listings {actual}; remaining {len(group)-actual}\n')
        f.write(f'Programme rows written: {sum(programme_counts.values())}\n')
        f.write('Unavailable sources: '+', '.join(x[0] for x in errors+failed_sources)+'\n')
        f.write('IMPORTANT: Channels without an EPGChannelID may require manual Assign EPG in TiviMate.\n')
        f.write('Local TV affiliates differ by city. No unsupported schedule was invented.\n')
    print('SCHEDULE VERDICTS:',json.dumps(status['schedule_verdicts'],sort_keys=True))
    print('DONE:',epg)
    print('IMPORTANT: a positive matching result is not equivalent to TiviMate auto-matching when the playlist ID is blank.')
    print('See EPG_Match_Report.csv and EPG_Summary.txt in the script folder')

if __name__=='__main__':main()
