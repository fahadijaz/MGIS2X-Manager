import pytest

from mgis2x_manager.ops.presets import delete_preset, get_preset, preset_names, save_preset


def test_save_get_list_delete():
    s = {}
    assert preset_names(s, 'export') == []
    name = save_preset(s, 'export', '  GeoJSON 4326 ', {'geojson': True, 'dst_epsg': 4326, 'junk': 1})
    assert name == 'GeoJSON 4326'
    assert get_preset(s, 'export', name) == {'geojson': True, 'dst_epsg': 4326}
    save_preset(s, 'export', 'a', {'shp': True})
    assert preset_names(s, 'export') == ['a', 'GeoJSON 4326']
    save_preset(s, 'export', 'a', {'shp': False})  # overwrite
    assert get_preset(s, 'export', 'a') == {'shp': False}
    assert preset_names(s, 'mymaps') == []  # kinds are separate
    delete_preset(s, 'export', 'a')
    delete_preset(s, 'export', 'missing')
    assert preset_names(s, 'export') == ['GeoJSON 4326']
    assert get_preset(s, 'export', 'missing') is None


def test_errors_and_damaged_settings():
    with pytest.raises(ValueError):
        save_preset({}, 'export', '  ', {})
    with pytest.raises(ValueError):
        preset_names({}, 'pdf')
    s = {'presets': {'mymaps': {'bad': 'not a dict'}}}
    assert get_preset(s, 'mymaps', 'bad') is None
    s = {'presets': 'broken'}
    assert preset_names(s, 'export') == []
