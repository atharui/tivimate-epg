import gzip
import tempfile
import unittest
from pathlib import Path
from epg_schedule import compare, prepare, ScheduleReview, read_schedules, feed_variant
import build_custom_epg as builder

def schedule(offset=0, titles=None):
    titles=titles or ['Friends','Seinfeld','Daily Show','News','Film','Comedy']
    return tuple((i*3600+offset,(i+1)*3600+offset,titles[i%len(titles)]) for i in range(60))

class ScheduleChecks(unittest.TestCase):
    def test_same_sequence(self):
        self.assertEqual(compare(schedule(),schedule())['relation'],'AGREES')
    def test_shifted_sequence(self):
        # Non-repeating sequence prevents a false 6-hour alias.
        titles=['Title '+str(i) for i in range(60)]
        for hours in (3,-3,24,-24,5.5):
            result=compare(schedule(titles=titles),schedule(int(hours*3600),titles))
            self.assertEqual(result['relation'],'SHIFTED_SEQUENCE')
            self.assertEqual(result['best']['offset_minutes'],-hours*60)
    def test_different_schedule(self):
        result=compare(schedule(),schedule(titles=['A','B','C','D','E','F']))
        self.assertEqual(result['relation'],'DISAGREES')
    def test_one_shared_title_not_proof(self):
        self.assertEqual(compare(schedule(titles=['Friends']),schedule(titles=['Friends']))['relation'],'INSUFFICIENT_EVIDENCE')
    def test_unavailable_alternative(self):
        a,b=('US2','one'),('US_ORG','two')
        r=ScheduleReview({b:schedule()},3600)
        chosen,status,score,comparisons,missing=r.resolve(a,[a,b])
        self.assertEqual(chosen,b);self.assertTrue(status.startswith('FALLBACK'))
        self.assertEqual(score,45);self.assertEqual(missing,[a])
    def test_conflicting_sources_not_guessed(self):
        a,b=('US2','one'),('US_ORG','two')
        r=ScheduleReview({a:schedule(),b:schedule(titles=['A','B','C','D','E','F'])},3600)
        self.assertEqual(r.resolve(a,[a,b])[1],'SCHEDULE_CONFLICT')
        self.assertIsNone(r.resolve(a,[a,b])[0])
    def test_family_not_independent(self):
        a,b,c=('US2','one'),('US_LOCALS1','two'),('US_ORG','three')
        r=ScheduleReview({x:schedule() for x in (a,b,c)},3600)
        self.assertEqual(r.resolve(a,[a,b])[2],65)
        self.assertEqual(r.resolve(a,[a,b,c])[2],80)
    def test_conflicting_intervals_excluded(self):
        self.assertEqual(prepare([(0,10,'a'),(5,15,'b'),(15,20,'c')]),((15,20,'c'),))
    def test_variant_tokens(self):
        self.assertEqual(feed_variant('TV Land (Pacific)'),'WEST')
        self.assertEqual(feed_variant('TV Land +1'),'PLUS_1')
        self.assertNotEqual(builder.normalize('Channel +1'),builder.normalize('Channel 1'))
        self.assertEqual(builder.family_key('ComedyCentral'),builder.family_key('Comedy Central HD Pacific'))
    def test_cross_country_diagnostic_not_auto(self):
        row={'Region':'USA','CountryCode':'US','ChannelName':'USA: Comedy Central','EPGChannelID':'comedycentral.us'}
        self.assertIsNone(builder.safe_match(row,builder.index_by_name({'UK1':[('ComedyCentral.uk',['Comedy Central'])]}))[0])
    def test_parse_timezones(self):
        xml='<tv><programme channel="a" start="20260101120000 +0300" stop="20260101130000 +0300"><title>Friends</title></programme></tv>'
        from epg_quality import timestamp
        now=timestamp('20260101093000 +0000')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.xml.gz'
            with gzip.open(p,'wb') as f:f.write(xml.encode())
            result=read_schedules(p,{'a'},now)
            self.assertTrue(ScheduleReview({('X','a'):result['a']},now).usable(('X','a')))
if __name__=='__main__':unittest.main()
