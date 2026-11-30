"""Terminal key encodings: modified Enter inserts a newline; other modified keys don't leak as text."""

import asyncio

import pytest
from prompt_toolkit.input.vt100_parser import Vt100Parser
from prompt_toolkit.keys import Keys

from py_term.ui import ENABLE_MODIFIED_KEYS, shifted_char  # importing py_term.ui registers the key sequences


def parse(data: str):
    keys = []
    parser = Vt100Parser(keys.append)
    parser.feed(data)
    parser.flush()
    return [k.key for k in keys]


@pytest.mark.parametrize("seq", ["\x1b[13;2u", "\x1b[27;2;13~", "\x1b[13;6u", "\x1b[13;5u", "\x1b[27;5;13~"])
def test_modified_enter_is_newline(seq):
    assert parse(seq) == [Keys.ControlJ]


def test_requests_modify_other_keys():
    assert ENABLE_MODIFIED_KEYS == "\x1b[>4;1m"


def test_plain_enter_still_submits():
    assert parse("\r") == [Keys.ControlM]


def test_other_modified_keys_are_ignored_not_inserted():
    assert parse("\x1b[53;6u\x1b[13;2u") == [Keys.Ignore, Keys.ControlJ]


def test_wordmark_is_four_lines_of_half_blocks():
    from py_term.banner import pixel_rows

    rows = pixel_rows(":PY")
    assert len(rows) == 4
    assert set("".join(rows)) <= set("█▀▄ ")
    assert rows[0].startswith(" ▄▄ █▀▀▀▄")


def test_layout_setting(shell):
    shell.run_cell("%config layout=box")
    assert shell.settings.layout == "box"
    shell.run_cell("%config layout=sideways")
    assert not shell.last_ok


# ── Shift+printable keys sent as escape sequences ──────────────────────────
# tmux with `extended-keys` in csi-u format sends Shift+Space as CSI 32;2u. Typing `x * 2` fast,
# Shift is still held from `*` when Space goes down; that once garbled the line.


@pytest.mark.parametrize(
    ("seq", "char"),
    [("\x1b[32;2u", " "), ("\x1b[27;2;32~", " "), ("\x1b[42;2u", "*"), ("\x1b[97;2u", "A"), ("\x1b[65;2u", "A")],
)
def test_shifted_char(seq, char):
    assert shifted_char(seq) == char


@pytest.mark.parametrize("seq", ["\x1b[32;5u", "\x1b[13;2u", "x", "\x1b[200;2u", "\x1b[32;2uX"])
def test_shifted_char_ignores_other_sequences(seq):
    assert shifted_char(seq) is None


@pytest.mark.parametrize(
    ("seq", "key"),
    [("\x1b[9;2u", Keys.BackTab), ("\x1b[127;2u", Keys.Backspace), ("\x1b[27;2u", Keys.Escape), ("\x1b[32;2u", Keys.Ignore)],
)
def test_shifted_special_keys(seq, key):
    assert parse(seq) == [key]


def typed(shell, data: str) -> str:
    """Feed raw terminal input through the real key bindings; return the input buffer's text."""
    from prompt_toolkit.application.current import create_app_session, set_app
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    from py_term.ui import Repl

    with create_pipe_input() as inp, create_app_session(input=inp, output=DummyOutput()):
        repl = Repl(shell)
        keys = []
        parser = Vt100Parser(keys.append)
        parser.feed(data)
        parser.flush()

        async def feed() -> None:  # typing starts completion tasks, which need a running loop
            with set_app(repl.app):
                repl.app.key_processor.feed_multiple(keys)
                repl.app.key_processor.process_keys()

        asyncio.run(feed())
        return repl.buffer.text


def test_shift_space_types_a_space(shell):
    assert typed(shell, "teto = 11 *\x1b[32;2u1621") == "teto = 11 * 1621"


def test_shifted_letters_and_symbols_type_themselves(shell):
    assert typed(shell, "x\x1b[27;2;32~\x1b[42;2u\x1b[97;2u") == "x *A"


def test_shift_backspace_deletes(shell):
    assert typed(shell, "abc\x1b[127;2u") == "ab"


def test_ctrl_combos_still_insert_nothing(shell):
    assert typed(shell, "ab\x1b[53;6u") == "ab"
