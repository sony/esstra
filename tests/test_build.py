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
                        ignore=shutil.ignore_patterns('*.so', '.git'))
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
