# Sports Data Coverage Audit

This report separates verified data-access type from HTTP reachability.

A failed HTTP probe does not override the registry's verified `access_status`.

## Summary

| Category | Count |
|---|---:|
| Already downloaded/local | 4 |
| Machine-readable, no new credential required | 50 |
| Machine-readable, key/token/approval required | 5 |
| Public results only, no verified bulk/API | 24 |
| Restricted bulk access | 1 |
| Unknown/unclassified | 0 |
| **Total** | **84** |

## already_local

| Sport | Provider | Access status | HTTP | Source |
|---|---|---|---:|---|
| baseball | Retrosheet | existing_local | 200 | https://www.retrosheet.org/downloads/csvdownloads.html |
| american_football | nflverse | existing_local | 200 | https://github.com/nflverse/nflverse-data/releases |
| cricket | Cricsheet | existing_local | 200 | https://cricsheet.org/downloads/ |
| soccer | StatsBomb Open Data | existing_local | 200 | https://github.com/statsbomb/open-data |

## machine_ready

| Sport | Provider | Access status | HTTP | Source |
|---|---|---|---:|---|
| basketball | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| basketball | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| basketball | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| basketball | SportsDataverse (sportsdataverse-py) | public_package | 200 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| basketball | SportsDataverse (sportsdataverse-py) | public_package | 200 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| american_football | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| american_football | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| american_football | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| ice_hockey | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| ice_hockey | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| ice_hockey | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| ice_hockey | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| ice_hockey | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| ice_hockey | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| ice_hockey | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| ice_hockey | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| baseball | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| softball | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| soccer | SportsDataverse (sportsdataverse-py) | public_package | 403 | https://sportsdataverse-py.sportsdataverse.org/docs/intro |
| tennis | Jeff Sackmann tennis archive | public_bulk_archive | 200 | https://github.com/Aneeshers/tennis-sackmann-archive |
| tennis | Jeff Sackmann tennis archive | public_bulk_archive | 200 | https://github.com/Aneeshers/tennis-sackmann-archive |
| tennis | Jeff Sackmann tennis archive | public_bulk_archive | 200 | https://github.com/Aneeshers/tennis-sackmann-archive |
| formula_1 | Jolpica F1 | public_api_and_delayed_bulk | 200 | https://api.jolpi.ca/docs/ |
| formula_1 | OpenF1 | public_api | 200 | https://openf1.org/docs/ |
| mma | Greco1899 UFCStats CSV archive | public_bulk_archive | 200 | https://github.com/Greco1899/scrape_ufc_stats |
| powerlifting | OpenPowerlifting | public_bulk | 200 | https://openpowerlifting.gitlab.io/opl-csv/bulk-csv.html |
| rugby_union | TheSportsDB API | public_api_limited | 200 | https://www.thesportsdb.com/API.php |
| rugby_league | TheSportsDB API | public_api_limited | 200 | https://www.thesportsdb.com/API.php |
| australian_rules | Squiggle AFL API | public_api | 200 | https://api.squiggle.com.au/ |
| lacrosse | TheSportsDB API | public_api_limited | 200 | https://www.thesportsdb.com/API.php |
| volleyball | TheSportsDB API | public_api_limited | 200 | https://www.thesportsdb.com/API.php |
| badminton | BWF Match Data archive | public_bulk_archive | 200 | https://github.com/SahilMotyar/bwf-match-data |
| table_tennis | TheSportsDB API | public_api_limited | 200 | https://www.thesportsdb.com/API.php |
| golf | TheSportsDB API | public_api_limited | 200 | https://www.thesportsdb.com/API.php |
| boxing | TheSportsDB API | public_api_limited | 200 | https://www.thesportsdb.com/API.php |
| judo | International Judo Federation public API | public_api | 200 | https://data.ijf.org/ |
| taekwondo | World Taekwondo Results | public_results_downloads | 200 | https://results.worldtaekwondo.org/competitions |
| nascar | NASCAR Feed API | public_api | 200 | https://feed.nascar.com/swagger/ui/index |
| motogp | MotoGP Pulselive Results API | public_undocumented_api | 200 | https://api.motogp.pulselive.com/motogp/v1/results/seasons |
| wec | FIA World Endurance Championship Results | public_structured_results | 200 | https://www.fiawec.com/en/page/resultats-1 |
| alpine_skiing | FIS Calendar & Results / XML | public_results_xml | 200 | https://www.fis-ski.com/DB |
| cross_country_skiing | FIS Calendar & Results / XML | public_results_xml | 200 | https://www.fis-ski.com/DB |
| ski_jumping | FIS Calendar & Results / XML | public_results_xml | 200 | https://www.fis-ski.com/DB |
| snowboarding | FIS Calendar & Results / XML | public_results_xml | 200 | https://www.fis-ski.com/DB |
| archery | World Archery Results API | public_undocumented_api | 200 | https://api.worldarchery.org/ |
| fencing | FIE Results + public historical dataset | public_results_plus_archive | 200 | https://fie.org/competitions |
| modern_pentathlon | UIPM Results / XML / Excel | public_downloads | 200 | https://uipmworld.org/events |
| sport_climbing | IFSC Distribution API | public_api | 200 | https://dapi.ifsc-climbing.org/ |
| esports_dota2 | OpenDota API | public_api | 200 | https://api.opendota.com/api |
| esports_counter_strike | CS2 Demo Archive + demoparser2 | public_bulk_archive | 200 | https://huggingface.co/datasets/Vasy7777/cs2-demo-archive |

## credential_or_approval_required

| Sport | Provider | Access status | HTTP | Source |
|---|---|---|---:|---|
| cycling | ProCyclingStats API | approval_required | 200 | https://www.procyclingstats.com/info/api |
| triathlon | World Triathlon API | api_key_required | 200 | https://developers.triathlon.org/ |
| esports_lol | Riot Games League API | api_key_required | 200 | https://developer.riotgames.com/apis |
| esports_valorant | Riot Games VALORANT API | production_approval_required | 200 | https://developer.riotgames.com/apis |
| esports_rocket_league | ballchasing.com API | api_token_required | 200 | https://ballchasing.com/doc/api |

## public_results_only

| Sport | Provider | Access status | HTTP | Source |
|---|---|---|---:|---|
| athletics | World Athletics Results + approved data collectors | public_results_no_verified_bulk | 200 | https://worldathletics.org/competition/calendar-results |
| swimming | World Aquatics Results | public_results_no_verified_bulk | 200 | https://www.worldaquatics.com/results |
| water_polo | World Aquatics Results | public_results_no_verified_bulk | 200 | https://www.worldaquatics.com/results |
| diving | World Aquatics Results | public_results_no_verified_bulk | 200 | https://www.worldaquatics.com/results |
| open_water_swimming | World Aquatics Results | public_results_no_verified_bulk | 200 | https://www.worldaquatics.com/results |
| gaelic_football | GAA Fixtures & Results | public_results_no_verified_bulk | 200 | https://www.gaa.ie/fixtures-results |
| field_hockey | FIH Tournament Management System | public_results_no_verified_bulk | 200 | https://tms.fih.ch/competitions |
| beach_volleyball | Volleyball World Beach Pro Tour | public_results_no_verified_bulk | 200 | https://en.volleyballworld.com/beachvolleyball/competitions/beach-pro-tour/ |
| squash | PSA Squash Tour Results | public_results_no_verified_bulk | 200 | https://www.psasquashtour.com/ |
| wrestling | United World Wrestling Results | public_results_no_verified_bulk | 200 | https://uww.org/athletes-results |
| bjj | IBJJF Results | public_results_no_verified_bulk | 200 | https://ibjjf.com/events/results |
| weightlifting | International Weightlifting Federation Results | public_results_no_verified_bulk | 403 | https://iwf.sport/results/results-by-events/ |
| indycar | IndyCar Official Results | public_results_no_verified_bulk | 200 | https://www.indycar.com/Results |
| formula_e | Formula E Official Results | public_results_no_verified_bulk | 200 | https://www.fiaformulae.com/en/results |
| wrc | WRC Official Results & Standings | public_results_no_verified_bulk | 403 | https://www.wrc.com/en/results-and-standings |
| biathlon | International Biathlon Union Results | public_results_no_verified_bulk | 200 | https://www.biathlonworld.com/results |
| speed_skating | ISU Speed Skating Results | public_results_no_verified_bulk | 200 | https://isu-skating.com/en/speed-skating/results/ |
| figure_skating | ISU Figure Skating Results | public_results_no_verified_bulk | 200 | https://isu-skating.com/en/figure-skating/results/ |
| bobsleigh | IBSF Results & Rankings | public_results_no_verified_bulk | 200 | https://www.ibsf.org/en/races-and-results |
| luge | International Luge Federation Results | public_results_no_verified_bulk | 200 | https://www.fil-luge.org/en/results |
| skeleton | IBSF Results & Rankings | public_results_no_verified_bulk | 200 | https://www.ibsf.org/en/races-and-results |
| gymnastics | World Gymnastics Results | public_results_no_verified_bulk | 200 | https://www.gymnastics.sport/site/events/results.php |
| shooting | ISSF Results Archive | public_results_no_verified_bulk | 200 | https://www.issf-sports.org/competitions/results |
| surfing | World Surf League Events & Results | public_results_no_verified_bulk | 200 | https://www.worldsurfleague.com/events |

## restricted

| Sport | Provider | Access status | HTTP | Source |
|---|---|---|---:|---|
| rowing | World Rowing Data Platform / Race Analysis | restricted_bulk | 200 | https://raceanalysis.worldrowing.com/ |

