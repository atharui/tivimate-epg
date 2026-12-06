"""Cross-source schedule evidence. UTC offsets are diagnostic, never applied."""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
from pathlib import Path
import gzip
import re
import unicodedata
import xml.etree.ElementTree as ET
from epg_quality import timestamp

@lru_cache(maxsize=65536)
def ts(value):
    return timestamp(value)

def title_key(value):
    return ' '.join(re.findall(r'\w+', unicodedata.normalize('NFKC',value or '').casefold()))

def feed_variant(value):
    value=value or ''
    shift=re.search(r'\+\s*(\d+)\b',value)
    if shift:return 'PLUS_'+shift.group(1)
    if re.search(r'\b(?:pacific|western|west|pt)\b',value,re.I):return 'WEST'
    if re.search(r'\b(?:eastern|east|et)\b',value,re.I):return 'EAST'
    return ''

def source_family(source):
    if source.endswith('_ORG'):return 'iptv-epg.org'
    if source.endswith('_PW'):return 'epg.pw'
    if source=='ARABIC_IIMNM':return 'iptv-org-aggregated'
    if source in ('BEIN_WEB','DE_SKY','DE_MAGENTA'):return 'm3u-edit.com'
    if source=='ARABIC_GUIDE':return 'github-arabic-guide'
    return 'epgshare01.online'

def read_schedules(path, wanted, now):
    """Parse the full XML before accepting it, but retain just a five-day window."""
    result=defaultdict(list)
    low,high=now-2*86400,now+3*86400
    with open(path,'rb') as raw:
        zipped=raw.read(2)==b'\x1f\x8b'
    with (gzip.open(path,'rb') if zipped else open(path,'rb')) as fh:
        root=None
        for event,el in ET.iterparse(fh,events=('start','end')):
            if root is None:
                root=el
                if root.tag!='tv':raise ValueError('Not XMLTV')
            if event!='end':continue
            if el.tag=='programme':
                cid=el.get('channel')
                if cid in wanted:
                    a,b=ts(el.get('start')),ts(el.get('stop'))
                    title=title_key(el.findtext('title'))
                    if a is not None and b is not None and a<b<=a+86400 and b>low and a<high and title:
                        result[cid].append((int(a),int(b),title))
            if el.tag in ('channel','programme'):
                el.clear();root.clear()
    return {cid:prepare(records) for cid,records in result.items()}

def prepare(records):
    """Remove duplicate and contradictory intervals before comparing sequences."""
    clean=[]
    for a,b,t in sorted(set(records)):
        if clean and a<clean[-1][1]:
            x,y,z=clean[-1]
            if t==z:
                clean[-1]=(x,max(y,b),z)
            else:
                # Exclude the entire contested interval rather than manufacture a title.
                clean[-1]=(x,max(y,b),'')
        elif clean and a==clean[-1][1] and t==clean[-1][2]:
            x,_,z=clean[-1];clean[-1]=(x,b,z)
        else:
            clean.append((a,b,t))
    return tuple(r for r in clean if r[2])

def active(records,now):
    return any(a<=now<b for a,b,_ in records)

def upcoming(records,now):
    # A gap at the build's exact second is not a missing schedule.
    return any(b>now and a<now+24*3600 for a,b,_ in records)

def id_feed_variant(cid):
    # XMLTV IDs often end in country/source suffixes: .pt is Portugal, not Pacific Time.
    stem,sep,variant=(cid or '').partition('@')
    return feed_variant(re.sub(r'\.[a-z]{2}(?:_\w+|\d+)?$', '', stem, flags=re.I)+(' '+variant if sep else ''))


def evidence_at(a,b,offset):
    i=j=overlap=agree=0
    titles=set(); transitions=0
    while i<len(a) and j<len(b):
        x,y,t=a[i];p,q,u=b[j];p+=offset;q+=offset
        duration=max(0,min(y,q)-max(x,p))
        if duration:
            overlap+=duration
            if t==u:
                agree+=duration;titles.add(t)
                if abs(x-p)<=120:transitions+=1
        if y<=q:i+=1
        if q<=y:j+=1
    return {'offset_minutes':offset/60,'overlap_hours':round(overlap/3600,2),
            'agreement':round(agree/overlap,3) if overlap else 0,
            'aligned_starts':transitions,'distinct_titles':len(titles)}

def strong(e):
    return e['overlap_hours']>=12 and e['agreement']>=.85 and e['aligned_starts']>=5 and e['distinct_titles']>=3

def long_agreement(result):
    e=result['zero']
    return (result['relation']=='AGREES' and e['overlap_hours']>=24
            and e['agreement']>=.9 and e['aligned_starts']>=10)

def compare(a,b):
    """Find offsets up to 24h using hourly probes and shared-title start differences."""
    zero=evidence_at(a,b,0)
    if strong(zero):return {'relation':'AGREES','best':zero,'zero':zero}
    starts=defaultdict(list)
    for x,_,t in b:starts[t].append(x)
    offsets=Counter()
    for x,_,t in a:
        for y in starts[t]:
            if abs(x-y)<=86400:offsets[x-y]+=1
    probes=set(range(-86400,86401,3600)) | {x for x,_ in offsets.most_common(24)}
    options=[evidence_at(a,b,s) for s in probes if s]
    reliable=[e for e in options if strong(e)]
    if reliable:
        best=max(reliable,key=lambda e:(e['agreement'],e['aligned_starts'],e['overlap_hours'],-abs(e['offset_minutes'])))
        return {'relation':'SHIFTED_SEQUENCE','best':best,'zero':zero}
    # Sparse or repetitive listings are not sufficient to call a conflict.
    relation='DISAGREES' if zero['overlap_hours']>=12 and zero['agreement']<.65 and len({r[2] for r in a})>=3 and len({r[2] for r in b})>=3 else 'INSUFFICIENT_EVIDENCE'
    return {'relation':relation,'best':zero,'zero':zero}

class ScheduleReview:
    def __init__(self,schedules,now):
        self.schedules=schedules;self.now=now;self.pairs={}
    def usable(self,c):
        return upcoming(self.schedules.get(c,()),self.now)
    def pair(self,a,b):
        key=(a,b)
        if key not in self.pairs:
            self.pairs[key]=compare(self.schedules[a],self.schedules[b])
        return self.pairs[key]
    def corroborating_triple(self,anchor,partners):
        # Three distinct distributors must agree pairwise, not merely with a
        # common anchor. Different websites may still share upstream data.
        partners=[c for c in partners if source_family(c[0])!=source_family(anchor[0])
                  and long_agreement(self.pair(anchor,c))]
        for b,c in combinations(partners,2):
            if source_family(b[0])!=source_family(c[0]) and long_agreement(self.pair(b,c)):
                return (anchor,b,c)
        return ()

    def resolve(self,preferred,candidates,*,retain_preferred=False):
        """Candidates must already denote the same explicit feed identity."""
        candidates=list(dict.fromkeys(candidates))
        available=[c for c in candidates if self.usable(c)]
        unavailable=[c for c in candidates if c not in available]
        chosen=preferred if preferred in available else (available[0] if available else None)
        if chosen is None:
            return None,'NO_CURRENT_SOURCE',0,[],unavailable
        comparisons=[]
        supported=set();conflict=False
        for c in available:
            if c==chosen:continue
            result=self.pair(chosen,c)
            comparisons.append({'candidate':c,**result})
            if result['relation']=='AGREES':supported.add(source_family(c[0]))
            if result['relation'] in ('DISAGREES','SHIFTED_SEQUENCE'):conflict=True
        if conflict:
            # Disagreement between sources is not proof the established feed is wrong.
            # Keep the existing strong identity only; do not select a disputed fallback.
            if retain_preferred and chosen==preferred:
                return chosen,'SCHEDULE_CONFLICT_RETAINED',35,comparisons,unavailable
            return None,'SCHEDULE_CONFLICT',20,comparisons,unavailable
        independent=supported-{source_family(chosen[0])}
        triple=self.corroborating_triple(chosen,available) if len(independent)>=2 else ()
        confidence=90 if triple else 80 if independent else 65 if supported else 45
        status='THREE_DISTRIBUTOR_AGREEMENT' if triple else 'CORROBORATED' if independent else 'SAME_FAMILY_AGREEMENT' if supported else 'UNCONFIRMED_SINGLE_OR_SPARSE_SOURCE'
        if triple:
            comparisons.append({'corroborating_triple':triple,'relation':'PAIRWISE_LONG_AGREEMENT',
                                'third_pair':self.pair(triple[1],triple[2])})
        if chosen!=preferred:status='FALLBACK_'+status
        return chosen,status,confidence,comparisons,unavailable
