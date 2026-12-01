"""TV Land country-feed identity and explicit alternative guides."""
import unittest
from collections import defaultdict
from build_custom_epg import (add_tv_land_choices, safe_match, comparable_candidates,
                              index_by_name, output_id, TVLAND_EAST_ID)

class TVLandTests(unittest.TestCase):
    @staticmethod
    def guides():
        return defaultdict(lambda:defaultdict(set)), defaultdict(list)

    def test_confirmed_row_selects_east_never_west(self):
        row={'Region':'USA','CountryCode':'US','ChannelName':'USA: TV LAND HD','EPGChannelID':''}
        east=('US2',TVLAND_EAST_ID)
        idx=index_by_name({'US2':[(east[1],[]),('TV.Land.HD.(Pacific).us2',[])],
                           'US_PW':[('465235',['TV Land HD']),('465362',['TV Land HD Pacific'])]})
        self.assertEqual(safe_match(row,idx),(east,'OBSERVED_TVLAND_EAST_FEED'))
        self.assertEqual(comparable_candidates(row,idx,east),[east,('US_PW','465235')])
        idx=index_by_name({'US2':[('TV.Land.HD.(Pacific).us2',[])],'US_PW':[('465362',[])]})
        self.assertEqual(safe_match(row,idx),(None,'TVLAND_EAST_SOURCE_UNAVAILABLE'))
    def test_known_eastern_fallback_keeps_canonical_id(self):
        row={'Region':'USA','CountryCode':'US','ChannelName':'USA: TV LAND HD','EPGChannelID':''}
        idx=index_by_name({'US_PW':[('465235',['TV Land HD']),('465362',['TV Land HD Pacific'])]})
        matched,reason=safe_match(row,idx)
        self.assertEqual(matched,('US_PW','465235'))
        self.assertEqual(output_id(row,matched),TVLAND_EAST_ID)
        sources,names=self.guides()
        sources['US_PW']['465235'].add(TVLAND_EAST_ID)
        names[TVLAND_EAST_ID].append(row['ChannelName'])
        count=add_tv_land_choices([row],{'US_PW':[('465235',[]),('465362',[])],'US2':[(TVLAND_EAST_ID,[])]},sources,names)
        self.assertEqual(count,1)
        self.assertEqual(sources['US_PW']['465235'],{TVLAND_EAST_ID})
        self.assertNotIn(TVLAND_EAST_ID,sources['US2'])
        self.assertEqual(names[TVLAND_EAST_ID],['TV Land EASTERN',row['ChannelName']])
        self.assertNotIn('465362',names)
        self.assertNotIn('465362',sources['US_PW'])
    def test_confirmed_east_only_without_existing_assignment(self):
        row={'Region':'USA','ChannelName':'USA: TV LAND HD','EPGChannelID':''}
        matched,names=self.guides()
        count=add_tv_land_choices([row],{'US2':[(TVLAND_EAST_ID,[]),('TV.Land.HD.(Pacific).us2',[])]},matched,names)
        self.assertEqual(count,1)
        self.assertEqual(names[TVLAND_EAST_ID],['TV Land EASTERN',row['ChannelName']])
        self.assertNotIn('TV.Land.HD.(Pacific).us2',names)
    def test_confirmed_row_does_not_publish_wrong_feed_if_east_unavailable(self):
        row={'Region':'USA','ChannelName':'USA: TV LAND HD','EPGChannelID':''}
        matched,names=self.guides()
        self.assertEqual(add_tv_land_choices([row],{'US2':[('TV.Land.HD.(Pacific).us2',[])]},matched,names),0)
        self.assertFalse(names)
    def test_east_and_pacific_choices_never_auto_use_generic_name(self):
        rows=[{'Region':'USA','ChannelName':'US: TV LAND HD'}]
        catalog={'US2':[('TV.Land.HD.us2',['TV Land HD']),
                        ('TV.Land.HD.(Pacific).us2',['TV Land HD Pacific'])]}
        matched,names=self.guides()
        count=add_tv_land_choices(rows,catalog,matched,names)
        self.assertEqual(count,2)
        self.assertEqual(matched['US2']['TV.Land.HD.us2'], {'TV.Land.HD.us2'})
        self.assertEqual(matched['US2']['TV.Land.HD.(Pacific).us2'], {'TV.Land.HD.(Pacific).us2'})
        self.assertTrue(any('EASTERN' in x for x in names['TV.Land.HD.us2']))
        self.assertTrue(any('PACIFIC' in x for x in names['TV.Land.HD.(Pacific).us2']))
        self.assertNotIn('USA: TV LAND HD',sum(names.values(), []))

    def test_missing_pacific_does_not_make_up_western_guide(self):
        rows=[{'Region':'USA','ChannelName':'US: TV LAND HD'}]
        matched,names=self.guides()
        count=add_tv_land_choices(rows,{'US2':[('TV.Land.HD.us2',[])]},matched,names)
        self.assertEqual(count,1)
        self.assertNotIn('TV.Land.HD.(Pacific).us2',names)

    def test_no_tvland_playlist_entry_means_no_manual_options(self):
        rows=[{'Region':'USA','ChannelName':'USA: USA NETWORK'}]
        matched,names=self.guides()
        count=add_tv_land_choices(rows,{'US2':[('TV.Land.HD.us2',[])]},matched,names)
        self.assertEqual(count,0)
        self.assertFalse(names)

if __name__=='__main__':
    unittest.main()
