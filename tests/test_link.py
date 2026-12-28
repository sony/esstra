# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation
# SPDX-License-Identifier: MIT

import os

import pytest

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
