import json
from unittest.mock import Mock

import pytest

from app.phase11.core import DEFAULTS, GameSession, ResourceError, _NES_SETUP_SHORTCUTS
from app.phase11.ui import Application, NAVY, ORANGE, NEON_GREEN, PANEL, WHITE, mac_button_background


def test_controller_setup_adds_missing_shortcuts_without_changing_bindings(tmp_path):
    exe = tmp_path / 'Mesen.exe'; exe.touch()
    rom = tmp_path / 'game.nes'; rom.touch()
    settings = {'Nes': {'Port1': {'Mapping1': {'A': 123}}},
                'Preferences': {'ShortcutKeys': [{'Shortcut': 101, 'KeyCombination': {'Key1': 77}}]}}
    (tmp_path / 'settings.json').write_text(json.dumps(settings))
    child = Mock(); child.poll.return_value = None
    launch = Mock(return_value=child)
    session = GameSession(launch)
    session.start(exe, rom, tmp_path, DEFAULTS, configure=True)
    result = json.loads((tmp_path / 'settings.json').read_text())
    keys = result['Preferences']['ShortcutKeys']
    assert keys[0] == settings['Preferences']['ShortcutKeys'][0]
    assert result['Nes']['Port1'] == settings['Nes']['Port1']
    assert {row['Shortcut'] for row in keys[1:]} == set(_NES_SETUP_SHORTCUTS) - {'FdsSwitchDiskSide'}
    assert launch.call_args.args[0] == [str(exe), '--tecmo-controller-setup']
    child.poll.return_value = 0
    session.start(exe, rom, tmp_path, DEFAULTS, configure=True)
    assert json.loads((tmp_path / 'settings.json').read_text())['Preferences']['ShortcutKeys'] == keys


def test_invalid_shortcuts_are_not_replaced(tmp_path):
    from app.phase11.core import ensure_controller_setup_shortcuts
    path = tmp_path / 'settings.json'
    original = '{"Preferences":{"ShortcutKeys":"invalid"}}'
    path.write_text(original)
    with pytest.raises(ResourceError):
        ensure_controller_setup_shortcuts(tmp_path)
    assert path.read_text() == original


def test_highlight_tracks_selected_team_not_keyboard_focus():
    class Card:
        def __init__(self, team): self._tecmo_team = team; self.colors = None
        def configure(self, **kwargs): self.colors = kwargs
    den, buf = Card('DEN'), Card('BUF')
    app = Mock(); app.menu_buttons = [den, buf]; app.selected = 0
    app._online_team_var = Mock(); app._online_team_var.get.return_value = 'BUF'
    Application.highlight(app)
    assert den.colors == {'bg': PANEL, 'fg': WHITE}
    assert buf.colors == {'bg': ORANGE, 'fg': NAVY}


def test_online_colors_follow_both_selections_and_clear_on_disconnect():
    class Card:
        def __init__(self, team): self._tecmo_team = team; self.colors = None
        def configure(self, **kwargs): self.colors = kwargs
    den, buf, jax = Card('DEN'), Card('BUF'), Card('JAX')
    app = Mock(); app.menu_buttons = [den, buf, jax]; app.selected = 0
    app._online_team_var = Mock(); app._online_team_var.get.return_value = 'BUF'
    app._online_opponent_team = 'JAX'
    Application.highlight(app)
    assert [x.colors['bg'] for x in (den, buf, jax)] == [PANEL, ORANGE, NEON_GREEN]
    app._online_opponent_team = 'DEN'
    Application.highlight(app)
    assert [x.colors['bg'] for x in (den, buf, jax)] == [NEON_GREEN, ORANGE, PANEL]
    app._online_opponent_team = None
    Application.highlight(app)
    assert [x.colors['bg'] for x in (den, buf, jax)] == [PANEL, ORANGE, PANEL]
    assert mac_button_background(NEON_GREEN) == NEON_GREEN
    assert mac_button_background(ORANGE) == ORANGE


def test_lobby_rosters_use_nine_offense_and_defense_lines_for_either_playbook():
    from app.phase14.model import DEFENSE, OFFENSE_STANDARD, OFFENSE_DUAL_RB, personnel_text_columns
    roles = set(DEFENSE + OFFENSE_STANDARD + OFFENSE_DUAL_RB)
    roster = [{'team': team, 'role': role, 'player': team + ' ' + role} for team in ('DEN','BUF') for role in roles]
    for team, book in [('DEN',0),('BUF',5)]:
        offense, defense = personnel_text_columns(roster,team,book)
        assert len(offense.splitlines()) == len(defense.splitlines()) == 9
        assert all(team + ' ' in line for line in offense.splitlines() + defense.splitlines())
        assert ('RB2  BUF RB2' in offense) == (book == 5)

def test_controller_setup_has_its_own_core_and_copies_saved_input_back(tmp_path):
    exe=tmp_path/'Mesen.exe';exe.write_bytes(b'game');setup=tmp_path/'MesenControllerSetup.exe';setup.write_bytes(b'setup');rom=tmp_path/'game.nes';rom.touch()
    core=tmp_path/'MesenCore.dll';core.write_bytes(b'game core')
    (tmp_path/'settings.json').write_text(json.dumps({'Nes':{'Port1':{'Mapping1':{'A':10}}},'Preferences':{}}))
    child=Mock();child.poll.return_value=None;launch=Mock(return_value=child)
    session=GameSession(launch);session.start(exe,rom,tmp_path,DEFAULTS,configure=True)
    isolated=tmp_path/'controller-setup'
    assert launch.call_args.args[0][0]==str(isolated/setup.name)
    assert launch.call_args.kwargs['cwd']==str(isolated)
    assert (isolated/setup.name).read_bytes()==b'setup'
    settings=json.loads((isolated/'settings.json').read_text());settings['Nes']['Port1']['Mapping1']['A']=99
    (isolated/'settings.json').write_text(json.dumps(settings));(isolated/'MesenCore.dll').write_bytes(b'controller core')
    child.poll.return_value=42
    assert session.poll()==42
    assert json.loads((tmp_path/'settings.json').read_text())['Nes']['Port1']['Mapping1']['A']==99
    assert core.read_bytes()==b'game core'

def test_cancelled_controller_setup_does_not_copy_changes(tmp_path):
    exe=tmp_path/'Mesen.exe';exe.touch();setup=tmp_path/'MesenControllerSetup.exe';setup.write_bytes(b'setup');rom=tmp_path/'game.nes';rom.touch()
    (tmp_path/'settings.json').write_text(json.dumps({'Nes':{'Port1':{'Mapping1':{'A':10}}},'Preferences':{}}))
    child=Mock();child.poll.return_value=None;session=GameSession(Mock(return_value=child));session.start(exe,rom,tmp_path,DEFAULTS,configure=True)
    path=tmp_path/'controller-setup'/'settings.json';cfg=json.loads(path.read_text());cfg['Nes']['Port1']['Mapping1']['A']=99;path.write_text(json.dumps(cfg))
    child.poll.return_value=0;session.poll()
    assert json.loads((tmp_path/'settings.json').read_text())['Nes']['Port1']['Mapping1']['A']==10
