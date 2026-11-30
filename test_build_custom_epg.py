"""Offline regression tests; do not require IPTV credentials or network access."""
import unittest
from collections import defaultdict
import build_custom_epg as guide

class ChannelMatchingTests(unittest.TestCase):
    def test_arabic_display_names(self):
        self.assertIn('ابو ظبي', guide.name_variants('ABU DHABI HD ◉ ابو ظبي'))
        self.assertIn('ad sport 1', guide.name_variants('AD SPORT 1 HD'))

    def test_country_extras(self):
        self.assertIn('TR_ORG',guide.country_sources({'Region':'EUROPE','CountryCode':'TR'}))
        self.assertIn('EG_ORG',guide.country_sources({'Region':'ARABIC','CountryCode':'AE'}))

    def test_prefer_existing_for_same_station(self):
        row={'Region':'ARABIC','CountryCode':'AE','ChannelName':'ABU DHABI HD'}
        options=[('AE_ORG','Abu.Dhabi.HD.ae'),('AE1','Abu.Dhabi.HD.ae')]
        self.assertEqual(guide.select_identical_station(row,options)[0],'AE1')

    def test_do_not_invent_local_us_affiliate(self):
        row={'Region':'USA','CountryCode':'US','EPGChannelID':'','ChannelName':'US: ABC'}
        self.assertIsNone(guide.select_identical_station(row,[('US_LOCALS1','KABC.us'),('US_LOCALS1','WABC.us')]))

    def test_match_us_callsign(self):
        row={'Region':'USA','CountryCode':'US','EPGChannelID':'','ChannelName':'US: ABC (KABC)'}
        ids={'US_LOCALS1':[('WABC.us',['WABC']),('KABC.us',['KABC'])]}
        match,kind=guide.pick_match(row,guide.index_by_name(ids))
        self.assertEqual(match,('US_LOCALS1','KABC.us'))

    def test_new_xmltv_sources_scoped_to_country(self):
        self.assertIn('ARABIC_IIMNM',guide.country_sources({'Region':'ARABIC','CountryCode':'AE'}))
        self.assertIn('DE_PW',guide.country_sources({'Region':'EUROPE','CountryCode':'DE'}))
        self.assertNotIn('DE_PW',guide.country_sources({'Region':'USA','CountryCode':'US'}))
    def test_strict_format_aliases(self):
        self.assertIn('rtlnitro',guide.expanded_name_keys('VIP DE : RTL NITRO HD'))
        self.assertIn('alkass 1',guide.expanded_name_keys('Al Kass One HD'))
        self.assertIn('alkass 1',guide.expanded_name_keys('ALKASS 1 4K ◉ الكأس 1'))
        self.assertNotEqual(guide.expanded_name_keys('MBC+ Drama'),guide.expanded_name_keys('MBC Drama'))
        self.assertNotEqual(guide.expanded_name_keys('Channel 1'),guide.expanded_name_keys('Channel +1'))
    def test_quality_only_provider_id_alias(self):
        row={'Region':'ARABIC','CountryCode':'AE','ChannelName':'AR: BEIN SPORTS 1 HD','EPGChannelID':'beINSports1.qa'}
        cat={'ARABIC_IIMNM':[('beINSports1.qa@SD',['beIN Sports 1']),('beINSports2.qa@SD',['beIN Sports 2'])]}
        expanded=guide.expanded_catalog_index(cat)
        self.assertEqual(guide.select_expanded_match(row,expanded,guide.index_by_name(cat)),('ARABIC_IIMNM','beINSports1.qa@SD'))
        self.assertNotEqual(guide.epg_id_as_name('AlJazeera.qa@Arabic'),guide.epg_id_as_name('AlJazeera.qa@English'))
    def test_vip_alias_recovers_exact_channel(self):
        row={'Region':'EUROPE','CountryCode':'DE','ChannelName':'VIP DE : RTL NITRO HD','EPGChannelID':''}
        cat={'DE1':[('RTLNitro.de',['RTL Nitro']),('RTLplus.de',['RTL Plus'])]}
        self.assertEqual(guide.select_expanded_match(row,guide.expanded_catalog_index(cat),guide.index_by_name(cat)),('DE1','RTLNitro.de'))
    def test_platform_prefix_not_auto_guess(self):
        row={'Region':'EUROPE','CountryCode':'DE','ChannelName':'JOYN DE: TLC','EPGChannelID':''}
        cat={'DE1':[('TLC.de',['TLC'])]}
        self.assertIsNone(guide.select_expanded_match(row,guide.expanded_catalog_index(cat),guide.index_by_name(cat)))
    def test_no_sports_fake_schedule(self):
        row={'Region':'USA','CountryCode':'US','EPGChannelID':'','ChannelName':'US: PPV EVENT 48'}
        match,_=guide.pick_match(row,guide.index_by_name({'US2':[('ESPN.us',['ESPN'])]}))
        self.assertIsNone(match)

if __name__=='__main__':unittest.main()
