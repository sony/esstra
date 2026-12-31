# SPDX-FileCopyrightText: Copyright 2026 Sony Group Corporation
# SPDX-License-Identifier: MIT

import shutil

import pytest

from conftest import ESSTRA_ROOT, run_command


@pytest.fixture
def source_copy(tmp_path):
    '''Copy the files needed to build ESSTRA'''
    root = tmp_path / 'esstra'
    root.mkdir()
    shutil.copy(ESSTRA_ROOT / 'Makefile', root)
    for name in ('core', 'link', 'util', 'third-party'):
        shutil.copytree(ESSTRA_ROOT / name, root / name,
                        ignore=shutil.ignore_patterns('*.so', '.git',
                                                      '.built-with'))
    return root


@pytest.mark.build_test(serial='01')
@pytest.mark.parametrize('name', ['core/esstracore.cpp', 'link/esstralink.c'])
def test_make_fails_if_component_fails(source_copy, name):
    '''Test to verify that `make` reports the failure of each component

    Test Steps:
        1) Break the source file of a component
        2) Run `make` and `make install`

    Expected Behaviour:
        Both fail, and nothing is installed
    '''
    with open(source_copy / name, 'a') as f:
        f.write('#error broken\n')
    installed = source_copy / 'installed'
    for target in ('all', f'install PREFIX={installed}'):
        _, stderr, returncode = run_command(f'make -C {source_copy} {target}')
        assert returncode != 0
        assert 'broken' in stderr
    assert not installed.exists()


@pytest.mark.build_test(serial='02')
def test_core_rebuilt_after_gcc_update(source_copy, tmp_path):
    '''Test to verify that ESSTRA Core is rebuilt when GCC has changed

    Test Steps:
        1) Build ESSTRA Core twice
        2) Build it again with g++ that reports another version

    Expected Behaviour:
        ESSTRA Core is not rebuilt in the second build, but is rebuilt when
        the version changes
    '''
    gcc = tmp_path / 'g++-other'
    gcc.write_text('#!/bin/sh\n'
                   '[ "$*" = -v ] && exec echo "gcc version 0.0.1"\n'
                   'exec g++ "$@"\n')
    gcc.chmod(0o755)

    rebuilt = []
    for options in ('', '', f'CXX={gcc}', f'CXX={gcc}', ''):
        stdout, _, _ = run_command(f'make -C {source_copy}/core {options}',
                                   step_name="Building", fail_on_error=True)
        rebuilt.append('-shared' in stdout)
    assert rebuilt == [True, False, True, False, True]


@pytest.mark.build_test(serial='03')
def test_build_flags_used(source_copy):
    '''Test to verify that build flags in the environment are used

    Test Steps:
        1) Build ESSTRA with CPPFLAGS and LDFLAGS set in the environment
        2) Check both plugins

    Expected Behaviour:
        Both flags take effect in both plugins
    '''
    header = source_copy / 'flag.h'
    header.write_text('__attribute__((used)) static int cppflags_used;\n')
    run_command(f'CPPFLAGS="-include {header}" LDFLAGS=-Wl,-z,now '
                f'make -C {source_copy}',
                step_name="Building", fail_on_error=True)
    for name in ('core/esstracore.so', 'link/esstralink.so'):
        stdout, _, _ = run_command(
            f'cd {source_copy} && nm {name} && readelf -d {name}',
            fail_on_error=True)
        assert 'cppflags_used' in stdout
        assert 'BIND_NOW' in stdout


@pytest.mark.build_test(serial='04')
def test_same_version_in_all_components():
    '''Test to verify that all components have the same version

    Test Steps:
        1) Run `esstra --version`
        2) Look for the version in the source files of both plugins

    Expected Behaviour:
        The versions are the same
    '''
    stdout, _, _ = run_command('util/esstra --version', fail_on_error=True)
    version = stdout.split()[-1]
    for name in ('core/esstracore.cpp', 'link/esstralink.c'):
        assert (f'tool_version = "{version}";'
                in (ESSTRA_ROOT / name).read_text())
