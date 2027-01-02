# SPDX-FileCopyrightText: Copyright 2024-2026 Sony Group Corporation
# SPDX-License-Identifier: MIT

import pytest
import yaml

from pathlib import Path

from conftest import run_command

ESSTRA_CORE = 'esstracore.so'
TEST_DIR = 'test_binaries'
ESSTRA_UTIL = 'util/esstra'


@pytest.mark.shrink_test(serial="01")
def test_shrink_basic(setup_test_files):
    '''Verify basic show command

    Command:
        $ python3 esstra.py shrink binary
        $ python3 esstra.py show binary

    Expected Behavior:
        YAML output should have 'SourceFiles' and 'SHA1'.
    '''
    binary = setup_test_files['with_metadata']
    cmd = (f'{ESSTRA_UTIL} shrink {binary} && {ESSTRA_UTIL} show {binary}')
    stdout, stderr, return_code = run_command(cmd)
    assert return_code == 0
    assert 'SourceFiles' in stdout
    assert 'SHA1' in stdout

@pytest.mark.shrink_test(serial="02")
def test_shrink_with_verbose(setup_test_files):
    '''Verify basic show command

    Command:
        $ python3 esstra.py shrink -v binary
        $ python3 esstra.py show binary

    Expected Behavior:
        Phrase 'shrinking metadata of' and '* done.' should be in stdout.
        YAML output should have 'SourceFiles' and 'SHA1'.
    '''
    binary = setup_test_files['with_metadata']
    cmd = (f'{ESSTRA_UTIL} shrink -v {binary} && {ESSTRA_UTIL} show {binary}')
    stdout, stderr, return_code = run_command(cmd)
    assert return_code == 0
    assert 'shrinking metadata of' in stderr
    assert '* done.' in stderr
    assert 'SourceFiles' in stdout
    assert 'SHA1' in stdout

@pytest.mark.shrink_test(serial="03")
def test_shrink_with_backup(setup_test_files):
    '''Verify 'esstra shrink' with backup option

    Command:
        $ python3 esstra.py shrink -b binary

    Expected Behavior:
        Backup file created with original metadata using `.bak` extension.
    '''
    binary = setup_test_files['with_metadata']
    cmd = (f'{ESSTRA_UTIL} shrink -b {binary} && {ESSTRA_UTIL} '
           f' show {binary}.bak')
    stdout, stderr, return_code = run_command(cmd)
    assert return_code == 0
    assert 'SourceFiles' in stdout
    assert 'SHA1' in stdout

    # Remove the backup file
    Path(f'{binary}.bak').unlink()


@pytest.mark.shrink_test(serial="04")
def test_shrink_with_backup_suffix(setup_test_files):
    '''Verify 'esstra shrink' with backup suffix option

    Command:
        $ python3 esstra.py shrink -b -s .backup binary

    Expected Behavior:
        Backup file created with original metadata using `.backup` extension.
    '''
    binary = setup_test_files['with_metadata']
    backup_extension = '.backup'
    cmd = (f'{ESSTRA_UTIL} shrink -b --backup-suffix {backup_extension}'
           f' {binary} && {ESSTRA_UTIL} show {binary}{backup_extension}')
    stdout, stderr, return_code = run_command(cmd)
    assert return_code == 0
    assert 'SourceFiles' in stdout
    assert 'SHA1' in stdout

    # Remove the backup file
    Path(f'{binary}{backup_extension}').unlink()


@pytest.mark.shrink_test(serial="05")
def test_shrink_with_backup_overwrite(setup_test_files):
    '''Verify 'esstra shrink' with backup overwrite option

    Command:
        $ python3 esstra.py shrink -b --backup-suffix .backup -O binary

    Expected Behavior:
        Backup file created with original metadata using `.backup` extension.
    '''
    binary = setup_test_files['with_metadata']
    backup_extension = '.backup'
    Path(f'{binary}{backup_extension}').write_text('old backup')
    cmd = (f'{ESSTRA_UTIL} shrink -b --backup-suffix {backup_extension} -O {binary} && '
           f'{ESSTRA_UTIL} show {binary}{backup_extension}')
    stdout, stderr, return_code = run_command(cmd)
    assert return_code == 0
    assert 'SourceFiles' in stdout
    assert 'SHA1' in stdout

    # Remove the backup file
    Path(f'{binary}{backup_extension}').unlink()


@pytest.mark.shrink_test(serial="06")
def test_shrink_with_multiple_binaries(setup_test_files):
    '''Verify 'esstra shrink' with multiple binaries

    Command:
        $ python3 esstra.py shrink bin1 bin2
        $ python3 esstra.py show bin1 bin2

    Expected Behavior:
        All binaries shrunk successfully.
        Exit code should be Zero.
        All binaries names should be in stdout.

    '''
    binaries = setup_test_files['with_multiple_metadata']
    binaries_list = binaries.split()
    cmd = (f'{ESSTRA_UTIL} shrink {binaries} && '
           f'{ESSTRA_UTIL} show {binaries}')
    stdout, stderr, return_code = run_command(cmd)
    assert return_code == 0
    assert stdout.count('Headers:') == len(binaries_list)
    assert 'SourceFiles' in stdout
    assert 'SHA1' in stdout
    for binary in binaries_list:
        assert binary in stdout


@pytest.mark.shrink_test(serial="07")
def test_shrink_non_existent_file(setup_test_files):
    '''Test the `esstra shrink` command on a non-existent file.

    Command:
        $ python3 esstra.py shrink non_existent file

    Expected Behavior:
        Exit code should be 1.
        'not found' message displayed.

    '''
    cmd = f'{ESSTRA_UTIL} shrink non_existent_file'
    stdout, stderr, return_code = run_command(cmd)
    assert return_code == 1
    assert 'not found' in stderr


@pytest.mark.shrink_test(serial="08")
def test_shrink_without_metadata(setup_test_files):
    '''Test the `esstra shrink` command with a binary without esstra metadata.

    Command:
        $ python3 esstra.py shrink binary_without_metadata

    Expected Behaviour:
        Error message indicating section not found
        Exit code should be 1.
    '''
    binary = setup_test_files['without_plugin']
    cmd = f'{ESSTRA_UTIL} shrink {binary}'
    stdout, stderr, return_code = run_command(cmd)
    assert return_code == 1
    assert "failed to update metadata: section not found: '.esstra'" in stderr


@pytest.mark.shrink_test(serial="09")
def test_shrink_with_ignore_errors(setup_test_files):
    '''Test the `esstra shrink` command with ignore errors option

    Command:
        $ python3 esstra.py shrink -I binary_without_metadata

    Expected Behaviour:
        Error message displayed but exit code 0.
        "errors ignored" message in stdout.
    '''
    binary = setup_test_files['without_plugin']
    cmd = f'{ESSTRA_UTIL} shrink -I {binary}'
    stdout, stderr, return_code = run_command(cmd)
    assert return_code == 0
    assert 'failed to update metadata' in stderr
    assert 'errors ignored.' in stderr


MIXED_METADATA = '''---
Headers:
  ToolName: {tool_name}
  ToolVersion: {tool_version}
  DataFormatVersion: {format_version}
  InputFileName: {name}.c
SourceFiles:
- Directory: /src
  Files:
  - File: {name}.c
    SHA1: {digit}000000000000000000000000000000000000000
'''


@pytest.fixture
def make_mixed_object(tmp_path):
    '''Return a function to create an object with two metadata documents'''
    def make(tool_versions=('0.6.0', '0.6.0'),
             format_versions=('0.2.0', '0.2.0'),
             tool_names=('ESSTRA Core', 'ESSTRA Core')):
        metadata = tmp_path / 'metadata'
        metadata.write_text(''.join(
            MIXED_METADATA.format(tool_name=tool_name, tool_version=tool,
                                  format_version=form, name=name, digit=digit)
            for tool_name, tool, form, name, digit in zip(
                tool_names, tool_versions, format_versions, 'ab', '12')))
        path = tmp_path / 'mixed.o'
        run_command(f'gcc -xc -c /dev/null -o {path} && '
                    f'objcopy --add-section .esstra={metadata} {path}',
                    step_name="Creating object", fail_on_error=True)
        return path

    return make


@pytest.mark.shrink_test(serial='10')
@pytest.mark.parametrize('tool_versions, oldest', [
    (('0.6.0', '0.6.1'), '0.6.0'),
    (('0.6.1', '0.6.0'), '0.6.0'),
    (('0.10.0', '0.9.0'), '0.9.0'),
])
def test_shrink_mixed_tool_versions(make_mixed_object, tool_versions, oldest):
    '''Test to verify that metadata of different releases can be merged

    Test Steps:
        1) Create an object with metadata of two releases of ESSTRA Core
        2) Run `show`, `shrink`, `show`, and `rm` on it

    Expected Behaviour:
        All commands succeed without any messages, and the merged metadata has
        the files of both and the oldest version
    '''
    path = make_mixed_object(tool_versions)
    for command in ('show', 'shrink', 'show'):
        stdout, stderr, returncode = run_command(
            f'{ESSTRA_UTIL} {command} {path}')
        assert returncode == 0, stderr
        assert stderr == ''
    metadata = yaml.safe_load(stdout)
    assert metadata['Headers']['ToolVersion'] == oldest
    assert [entry['File'] for entry in metadata['SourceFiles'][0]['Files']
            ] == ['a.c', 'b.c']
    _, stderr, returncode = run_command(f'{ESSTRA_UTIL} rm {path}')
    assert returncode == 0, stderr


@pytest.mark.shrink_test(serial='11')
@pytest.mark.parametrize('mixed, message', [
    ({'format_versions': ('0.2.0', '0.1.0')},
     "cannot accept DataFormatVersion: '0.1.0'"),
    ({'tool_names': ('ESSTRA Core', 'Another Tool')},
     "header value mismatch: 'ToolName':'Another Tool'"),
])
def test_shrink_mixed_formats_rejected(make_mixed_object, mixed, message):
    '''Test to verify that metadata of different formats or tools is not merged

    Test Steps:
        1) Create an object with metadata in two versions of the data format or
           of two tools
        2) Run `shrink` on it

    Expected Behaviour:
        The command fails with the reason, and the object is not modified
    '''
    path = make_mixed_object(**mixed)
    original = path.read_bytes()
    _, stderr, returncode = run_command(f'{ESSTRA_UTIL} shrink {path}')
    assert returncode != 0
    assert message in stderr
    assert path.read_bytes() == original


@pytest.mark.shrink_test(serial="12")
def test_shrink_file_prefix_map_partial_name(source_tree,
                                             get_esstra_so_link_paths):
    '''Verify that `--file-prefix-map` matches whole directory names

    Command:
        $ python3 esstra.py shrink --file-prefix-map=<source tree>/in:/x binary
        $ python3 esstra.py show binary

    Expected Behavior:
        The directory 'inc' is not replaced.
    '''
    core, _ = get_esstra_so_link_paths
    run_command(f'cd {source_tree} && gcc -fplugin={core} -c main.c -o main.o',
                step_name="Compiling", fail_on_error=True)

    binary = source_tree / 'main.o'
    cmd = (f'{ESSTRA_UTIL} shrink --file-prefix-map={source_tree}/in:/x '
           f'{binary} && {ESSTRA_UTIL} show {binary}')
    stdout, stderr, return_code = run_command(cmd)
    assert return_code == 0, stderr
    document = yaml.safe_load(stdout)
    directories = str(document)
    assert f'{source_tree}/inc' in directories
    assert '/x' not in directories
