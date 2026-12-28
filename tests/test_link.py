# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation
# SPDX-License-Identifier: MIT

import hashlib
import os

import pytest
import yaml

from conftest import list_files, read_metadata, run_command


def link_command(esstra_paths, output, plugin_options=''):
    '''Return a command that builds the source tree with ESSTRA Link'''
    core, link = esstra_paths
    return (f'gcc -fplugin={core} -Wl,-plugin={link}{plugin_options} '
            f'main.c helper.c -o {output}')


@pytest.mark.link_test(serial='01')
def test_link_merges_metadata(source_tree, get_esstra_so_link_paths,
                              tmp_path):
    '''Test to verify that duplicates are removed and no file is lost

    Test Steps:
        1) Build the same program with and without ESSTRA Link
        2) Compare the metadata of the two binaries

    Expected Behaviour:
        The binary linked with ESSTRA Link has a single document, which has
        each file of the other binary exactly once
    '''
    core, _ = get_esstra_so_link_paths
    run_command(f'cd {source_tree} && '
                f'gcc -fplugin={core} main.c helper.c -o plain && '
                + link_command(get_esstra_so_link_paths, 'merged'),
                step_name="Building", fail_on_error=True)

    plain = read_metadata(source_tree / 'plain', tmp_path)
    merged = read_metadata(source_tree / 'merged', tmp_path)
    assert len(plain) == 2
    assert len(merged) == 1
    assert len(list_files(plain)) > len(set(list_files(plain)))
    assert sorted(list_files(merged)) == sorted(set(list_files(plain)))

    stdout, _, _ = run_command(f'{source_tree}/merged', fail_on_error=True)
    assert stdout == '4\n'


@pytest.mark.link_test(serial='02')
def test_link_file_prefix_map(source_tree, get_esstra_so_link_paths,
                              tmp_path):
    '''Test to verify the `file-prefix-map` option of ESSTRA Link

    Test Steps:
        1) Link with and without the option that replaces the path of the
           source tree
        2) Compare the recorded directories

    Expected Behaviour:
        Only the directories in the source tree are replaced
    '''
    option = f',-plugin-opt=file-prefix-map={source_tree}:/x'
    run_command(f'cd {source_tree} && '
                + link_command(get_esstra_so_link_paths, 'plain') + ' && '
                + link_command(get_esstra_so_link_paths, 'mapped', option),
                step_name="Building", fail_on_error=True)

    plain = list_files(read_metadata(source_tree / 'plain', tmp_path))
    mapped = list_files(read_metadata(source_tree / 'mapped', tmp_path))
    assert sorted(mapped) != sorted(plain)
    assert sorted(mapped) == sorted(
        (directory.replace(str(source_tree), '/x'), name, sha1)
        for directory, name, sha1 in plain)


@pytest.mark.link_test(serial='03')
def test_link_reports_utility_failure(source_tree, get_esstra_so_link_paths,
                                      tmp_path, monkeypatch):
    '''Test to verify that a failure of ESSTRA Utility is not hidden

    Test Steps:
        1) Put an `esstra` command that always fails on the PATH
        2) Link with ESSTRA Link

    Expected Behaviour:
        An error message is displayed. The return code is not checked,
        because GNU ld ignores errors in the cleanup of a plugin
    '''
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    command = bin_dir / 'esstra'
    command.write_text('#!/bin/sh\nexit 1\n')
    command.chmod(0o755)
    monkeypatch.setenv('PATH', f"{bin_dir}{os.pathsep}{os.environ['PATH']}")

    _, stderr, _ = run_command(
        f'cd {source_tree} && '
        + link_command(get_esstra_so_link_paths, 'app'))
    assert 'ESSTRA Utility failed' in stderr


@pytest.mark.link_test(serial='04')
def test_link_metadata_format(source_tree, get_esstra_so_link_paths,
                              tmp_path):
    '''Test to verify the format of the merged metadata

    Test Steps:
        1) Build a shared library with ESSTRA Link
        2) Compare the metadata with the expected text

    Expected Behaviour:
        The names, order, and nesting of the fields are those of the data
        format version written in the metadata
    '''
    core, link = get_esstra_so_link_paths
    run_command(f'cd {source_tree} && '
                f'gcc -nostdinc -fplugin={core} -Wl,-plugin={link} '
                '-shared -fPIC helper.c -o helper.so',
                step_name="Building", fail_on_error=True)

    document, = read_metadata(source_tree / 'helper.so', tmp_path)
    version = document['Headers']['ToolVersion']
    source = (source_tree / 'helper.c').read_bytes()
    header = (source_tree / 'inc/util.h').read_bytes()
    assert yaml.safe_dump(document, sort_keys=False) == f'''\
Headers:
  ToolName: ESSTRA Core
  ToolVersion: {version}
  DataFormatVersion: 0.2.0
  InputFileNames:
  - helper.c
  BinaryFile: {source_tree}/helper.so
SourceFiles:
- Directory: {source_tree}
  Files:
  - File: helper.c
    SHA1: {hashlib.sha1(source).hexdigest()}
- Directory: {source_tree}/inc
  Files:
  - File: util.h
    SHA1: {hashlib.sha1(header).hexdigest()}
'''


@pytest.mark.link_test(serial='05')
def test_link_reproducible(source_tree, get_esstra_so_link_paths):
    '''Test to verify that building twice gives the same binaries

    Test Steps:
        1) Build several programs one by one with ESSTRA Core and ESSTRA Link
        2) Build them again in the same directory, in parallel
        3) Compare the binaries

    Expected Behaviour:
        Each binary is identical in the two builds
    '''
    core, link = get_esstra_so_link_paths
    names = [f'app{number}' for number in range(8)]
    (source_tree / 'Makefile').write_text(
        f'all: {" ".join(names)}\n'
        f'{" ".join(names)}: main.o helper.o\n'
        f'\tgcc -Wl,-plugin={link} $^ -o $@\n'
        '%.o: %.c\n'
        f'\tgcc -fplugin={core} -c $< -o $@\n')

    builds = []
    for jobs in (1, len(names)):
        run_command(f'make -C {source_tree} -B -j{jobs}',
                    step_name="Building", fail_on_error=True)
        builds.append({name: (source_tree / name).read_bytes()
                       for name in names})
    serial, parallel = builds
    for name in names:
        assert serial[name] == parallel[name], name


@pytest.mark.link_test(serial='06')
@pytest.mark.parametrize('options, expected', [
    ('', []),
    ('verbose', ['now optimizing']),
    ('debug', ['now optimizing', 'debug mode enabled']),
    ('verbose silent', []),
])
def test_link_message_options(source_tree, get_esstra_so_link_paths,
                              options, expected):
    '''Test to verify the options that control messages

    Test Steps:
        1) Link with the options
        2) Check which kinds of messages are displayed

    Expected Behaviour:
        `verbose` displays information, `debug` also displays debug messages,
        and nothing is displayed otherwise
    '''
    arguments = ''.join(f',-plugin-opt={option}'
                        for option in options.split())
    stdout, stderr, _ = run_command(
        f'cd {source_tree} && '
        + link_command(get_esstra_so_link_paths, 'app', arguments),
        step_name="Building", fail_on_error=True)
    output = stdout + stderr
    assert [message for message in ('now optimizing', 'debug mode enabled')
            if message in output] == expected
    assert bool(output) == bool(expected)


@pytest.mark.link_test(serial='07')
@pytest.mark.parametrize('options, displayed', [
    ('unknown', True),
    ('silent unknown', False),
    ('silent show-error unknown', True),
])
def test_link_invalid_options(source_tree, get_esstra_so_link_paths,
                              options, displayed):
    '''Test to verify that invalid options are rejected

    Test Steps:
        1) Link with the options
        2) Check the return code, the error message, and the output file

    Expected Behaviour:
        Linking fails without creating the output file. The reason is
        displayed unless `silent` is specified without `show-error`
    '''
    arguments = ''.join(f',-plugin-opt={option}'
                        for option in options.split())
    _, stderr, return_code = run_command(
        f'cd {source_tree} && '
        + link_command(get_esstra_so_link_paths, 'app', arguments))
    assert return_code != 0
    assert not (source_tree / 'app').exists()
    assert ('invalid option' in stderr) == displayed
