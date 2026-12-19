"""After vintage.apply(), resolve_paths must still point Northern Ireland at the CURRENT results file
(Northern Ireland has no 2011 timetable), not at the 2011 output folder. Found in the first real 2011 run."""
import os

import vintage

CFG = {"data_output": "./data/data_output", "outfile_ni": "NI_results.csv", "input_vintage": "2011"}


def test_ni_path_survives_apply():
    applied = vintage.apply(CFG)
    assert applied["data_output"] != os.path.normpath(CFG["data_output"])
    ni = vintage.resolve_paths(applied)["nation_results"][2]
    assert ni == os.path.join("data", "data_output", "NI_results.csv")


def test_ni_path_without_apply_is_the_same():
    assert vintage.resolve_paths(CFG)["nation_results"][2] == os.path.join("data", "data_output", "NI_results.csv")


def test_apply_twice_is_stable():
    once = vintage.apply(CFG)
    twice = vintage.apply(once)
    assert vintage.resolve_paths(twice)["nation_results"][2] == vintage.resolve_paths(once)["nation_results"][2]


def test_2011_gb_results_stay_in_the_2011_folder():
    paths = vintage.resolve_paths(vintage.apply(CFG))
    assert paths["nation_results"][0].startswith(os.path.join("data", "data_output_2011"))
    assert paths["nation_results"][1].startswith(os.path.join("data", "data_output_2011"))
    assert paths["uk_table"].startswith(os.path.join("data", "data_output_2011"))
