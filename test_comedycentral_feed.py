"""A single user-observed title cannot establish a Comedy Central feed."""
import unittest
import build_custom_epg as g

class ComedyCentralUKFeedTests(unittest.TestCase):
    def setUp(self):
        self.us={'Region':'USA','CountryCode':'US',
                 'ChannelName':'USA: COMEDY CENTRAL','EPGChannelID':'comedycentral.us'}
        self.idx=g.index_by_name({
            'US2':[('Comedy.Central.HD.us2',['Comedy Central HD'])],
            'UK1':[('ComedyCentral.uk',['Comedy Central'])]})

    def test_single_observation_does_not_force_uk_feed(self):
        match,reason=g.safe_match(self.us,self.idx)
        self.assertIsNone(match)
        self.assertEqual(reason,'COMEDY_CENTRAL_FEED_UNVERIFIED')

    def test_does_not_rewrite_a_real_uk_entry(self):
        row={'Region':'EUROPE','CountryCode':'UK','ChannelName':'UK: COMEDY CENTRAL','EPGChannelID':'comedycentral.uk'}
        match,reason=g.safe_match(row,self.idx)
        self.assertEqual(match,('UK1','ComedyCentral.uk'))
        self.assertNotEqual(reason,'OBSERVED_UK_COMEDY_CENTRAL_FEED')

    def test_no_uk_source_leaves_wrong_us_guide_unassigned(self):
        idx=g.index_by_name({'US2':[('Comedy.Central.HD.us2',['Comedy Central HD'])]})
        match,reason=g.safe_match(self.us,idx)
        self.assertIsNone(match)
        self.assertEqual(reason,'COMEDY_CENTRAL_FEED_UNVERIFIED')

    def test_other_usa_channels_not_overridden(self):
        row=dict(self.us,ChannelName='USA: COMEDY CENTRAL EXTRA')
        match,reason=g.safe_match(row,self.idx)
        self.assertNotEqual(reason,'OBSERVED_UK_COMEDY_CENTRAL_FEED')

if __name__=='__main__':unittest.main()

