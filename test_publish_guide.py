import gzip,csv,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone
from xml.etree import ElementTree as ET
import publish_guide as pg

class PublicationTests(unittest.TestCase):
 def test_coverage_uses_cleaned_programmes_not_old_csv_counts(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);base=p/'source';base.mkdir()
   xml='''<tv><channel id="a"><display-name>A</display-name></channel><programme start="20261112120000 +0000" stop="20261112130000 +0000" channel="a"><title>A</title></programme></tv>'''
   with gzip.open(base/'clean.gz','wb') as f:f.write(xml.encode())
   with (base/'EPG_Match_Report.csv').open('w',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=['Region','EPGChannelID','FinalEPGID','AvailableProgrammes']);w.writeheader()
    w.writerows([{'Region':'USA','EPGChannelID':'a','FinalEPGID':'a','AvailableProgrammes':'99'}, {'Region':'USA','EPGChannelID':'b','FinalEPGID':'b','AvailableProgrammes':'99'}])
   r=pg.validate_and_publish(base/'clean.gz',p/'site',min_channels=1,min_programmes=1,min_recent_sample=0)
   self.assertEqual(r['actual_listed_channels'],1)
   self.assertEqual(r['coverage_by_region']['USA']['without_programmes'],1)
 def test_public_counts_and_coverage_changes_follow_cleaned_xml(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);base=p/'source';base.mkdir();(base/'previous').mkdir()
   with gzip.open(base/'clean.gz','wb') as f:f.write(b'<tv><channel id="a"/><programme channel="a" start="20261112120000 +0000" stop="20261112130000 +0000"><title>A</title></programme></tv>')
   columns=['Region','CountryCode','ChannelName','EPGChannelID','FinalEPGID','AvailableProgrammes','MatchStatus','ManualReviewIDs']
   a=dict(Region='USA',CountryCode='US',ChannelName='A',EPGChannelID='a',FinalEPGID='a',AvailableProgrammes='99',MatchStatus='MATCHED',ManualReviewIDs='missing')
   b=dict(a,ChannelName='B',EPGChannelID='b',FinalEPGID='b')
   for path,records in ((base/'EPG_Public_Review.csv',[a,b]),(base/'previous'/'EPG_Public_Review.csv',[dict(a,AvailableProgrammes='0'),b])):
    with path.open('w',encoding='utf-8',newline='') as f:
     w=csv.DictWriter(f,fieldnames=columns);w.writeheader();w.writerows(records)
   report=pg.validate_and_publish(base/'clean.gz',p/'site',min_channels=1,min_programmes=1,min_recent_sample=0)
   self.assertEqual(report['coverage_changes'],dict(previous=1,current=1,restored_or_added=1,lost=1))
   with (base/'EPG_Public_Review.csv').open(encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
   self.assertEqual([r['AvailableProgrammes'] for r in rows],['1','0'])
   self.assertEqual(rows[1]['MatchStatus'],'NO_CURRENT_PROGRAMMES')
   self.assertEqual(rows[0]['ManualReviewIDs'],'')
   with (base/'EPG_Coverage_Changes.csv').open(encoding='utf-8-sig') as f:changes=list(csv.DictReader(f))
   self.assertEqual({r['Change'] for r in changes},{'RESTORED_OR_ADDED','LOST'})
 def test_horizon_counts_union_and_gaps(self):
  h,g=pg.horizon_metrics([(-3600,3600),(1800,7200),(10800,14400)],0,18000)
  self.assertEqual((h,g),(3,1))
  self.assertEqual(pg.horizon_metrics([],0,72*3600),(0,72))
 def test_orphan_programme_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)
   with gzip.open(p/'guide.gz','wb') as f:f.write(b'<tv><programme start="20261112120000 +0000" stop="20261112130000 +0000" channel="notfound"><title>Wrong</title></programme></tv>')
   with self.assertRaises(RuntimeError):pg.validate_and_publish(p/'guide.gz',p/'site',min_channels=0,min_programmes=1,min_recent_sample=0)
if __name__=='__main__':unittest.main()
