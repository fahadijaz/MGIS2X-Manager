"""Experiment designs: starter designs, saved designs, MiniGIS pattern files."""
import json

import pytest

from mgis2x_manager.ops import experiment as ex
from mgis2x_manager.ops import experiment_presets as pr
from mgis2x_manager.ops.experiment import (CountAndValue, ExperimentError,
                                           ExperimentPattern, MachinePattern,
                                           ValuesPattern)


def full_pattern():
    return ExperimentPattern(
        name='Everything', advanced_mode=True, rows=3, cols=4,
        use_parcel_width_pattern=True, parcel_width=1.65,
        parcel_width_pattern=ValuesPattern('w', [CountAndValue(2, 1.5),
                                                 CountAndValue(1, 3.0, False)]),
        use_way_width_pattern=True,
        way_width_pattern=ValuesPattern('way', [CountAndValue(1, 2.0)], True, 6.5),
        base_width=0.25, irrigation_experiment=True, irrigation_pre_bed_start=1.25,
        use_machine_pattern=True, machine_pattern=MachinePattern('drill', 3.0, 2),
        maintenance_ways=True, maintenance_ways_distance_to_parcels=0.5,
        maintenance_ways_allow_in_parcels=True)


def test_every_starter_design_builds():
    starters = pr.starter_presets()
    assert starters[0].name == 'Default' and starters[0].pattern == ExperimentPattern()
    names = [p.name for p in starters]
    assert len(set(names)) == len(names) >= 10
    for p in starters:
        assert p.builtin and p.category and p.description
        assert ex.validate(p.pattern) == [], p.name
        assert ex.machine_width_mismatch(p.pattern) is None, p.name
        assert ex.build(p.pattern).parcels, p.name
    assert any(p.pattern.irrigation_experiment for p in starters)


def test_saved_designs_survive_the_settings_file():
    settings = {}
    pr.save_preset(settings, full_pattern(), 'Oats', 'all options on')
    settings = json.loads(json.dumps(settings))           # as written to disk
    got = pr.get_preset(settings, 'everything')            # name ignores case
    assert got.pattern == full_pattern()
    assert (got.category, got.description, got.builtin) == ('Oats', 'all options on',
                                                            False)
    listed = pr.all_presets(settings)
    assert listed[0].name == 'Everything'
    assert pr.categories(listed)[:2] == ['Oats', 'Basic']


def test_a_saved_design_replaces_the_starter_of_that_name_until_deleted():
    settings = {}
    mine = ExperimentPattern(name='default', rows=3)
    pr.save_preset(settings, mine)
    assert [p for p in pr.all_presets(settings) if p.name.lower() == 'default'] == \
        [pr.Preset(mine, pr.CATEGORY_CUSTOM, '', False)]
    assert pr.delete_preset(settings, 'DEFAULT') is True
    assert pr.get_preset(settings, 'Default').builtin
    assert pr.delete_preset(settings, 'Default') is False
    with pytest.raises(ValueError):
        pr.save_preset(settings, ExperimentPattern(name='  '))


def test_damaged_settings_do_not_break_the_list():
    settings = {pr.SETTINGS_KEY: {'odd': {'pattern': {'rows': 'many', 'cols': 7,
                                                      'parcel_width_pattern': 5,
                                                      'unknown': 1}},
                                  'worse': 'text'}}
    odd = pr.get_preset(settings, 'odd')
    assert (odd.pattern.rows, odd.pattern.cols) == (10, 7)
    assert odd.pattern.parcel_width_pattern is None


def test_value_patterns_and_machines_are_saved_by_kind():
    settings = {}
    pr.save_value_pattern(settings, 'way_width',
                          ValuesPattern('2 1 2', [CountAndValue(1, 2.0)]))
    pr.save_machine(settings, MachinePattern('Drill', 3.0, 2))
    settings = json.loads(json.dumps(settings))
    assert pr.value_patterns(settings, 'way_width')[0].expand(2) == [2.0, 2.0]
    assert pr.value_patterns(settings, 'base_width') == []
    assert pr.machines(settings) == [MachinePattern('Drill', 3.0, 2)]
    pr.delete_value_pattern(settings, 'way_width', '2 1 2')
    pr.delete_machine(settings, 'Drill')
    assert pr.value_patterns(settings, 'way_width') == [] and pr.machines(settings) == []
    with pytest.raises(ValueError):
        pr.value_patterns(settings, 'height')


def test_minigis_experiment_file_round_trip():
    text = pr.write_experiment_patterns([full_pattern(), ExperimentPattern()])
    assert text.startswith('<?xml version="1.0"?>\n<ArrayOfExperimentPattern')
    assert '<ParcelWidth>1.65</ParcelWidth>' in text and '<Rows>3</Rows>' in text
    assert '<AdvancedMode>true</AdvancedMode>' in text
    back = pr.read_experiment_patterns(text)
    assert back == [full_pattern(), ExperimentPattern()]


def test_reads_a_file_as_dotnet_writes_it():
    text = '''<?xml version="1.0"?>
<ArrayOfExperimentPattern xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema">
  <ExperimentPattern>
    <Name>Field A</Name>
    <AdvancedMode>true</AdvancedMode>
    <Rows>10</Rows>
    <Cols>16</Cols>
    <ParcelWidth>1.65</ParcelWidth>
    <ParcelWidthPattern xsi:nil="true" />
    <UseParcelLengthPattern>true</UseParcelLengthPattern>
    <ParcelLengthPattern>
      <Name>8 og 4</Name>
      <CountsAndValues>
        <CountAndValue><Count>1</Count><Value>8</Value><Active>true</Active></CountAndValue>
        <CountAndValue><Count>1</Count><Value>4</Value><Active>true</Active></CountAndValue>
      </CountsAndValues>
      <SpecialValueActive>false</SpecialValueActive>
      <SpecialValue>0</SpecialValue>
    </ParcelLengthPattern>
    <WayWidth>2.2</WayWidth>
    <BaseWidth>1</BaseWidth>
    <MachinePattern>
      <Name />
      <WorkingWidth>0</WorkingWidth>
      <SectionCount>0</SectionCount>
    </MachinePattern>
  </ExperimentPattern>
  <ExperimentPattern><Name /></ExperimentPattern>
</ArrayOfExperimentPattern>'''
    (pat,) = pr.read_experiment_patterns(text)          # the nameless one is dropped
    assert (pat.name, pat.rows, pat.cols, pat.parcel_width) == ('Field A', 10, 16, 1.65)
    assert pat.parcel_width_pattern is None
    assert pat.parcel_length_pattern.expand(3) == [8.0, 4.0, 8.0]
    assert ex.dimensions(pat).parcel_lengths[:2] == [8.0, 4.0]
    assert ex.validate(pat) == []


def test_value_and_machine_files_and_wrong_file_kind():
    vals = [ValuesPattern('a', [CountAndValue(3, 0.5)], True, 1.5)]
    assert pr.read_value_patterns(pr.write_value_patterns(vals)) == vals
    ms = [MachinePattern('m', 2.5, 4)]
    assert pr.read_machine_patterns(pr.write_machine_patterns(ms)) == ms
    with pytest.raises(ExperimentError, match='ArrayOfMachinePattern'):
        pr.read_experiment_patterns(pr.write_machine_patterns(ms))
    with pytest.raises(ExperimentError, match='readable'):
        pr.read_value_patterns('not xml')
