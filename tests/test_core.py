# SPDX-FileCopyrightText: Copyright 2024-2026 Sony Group Corporation
# SPDX-License-Identifier: MIT

import hashlib
import re
import shutil

import pytest
import yaml
from pathlib import Path

from conftest import (ESSTRA_FILE_NAME, ESSTRA_ROOT, list_files, read_metadata,
                      run_command)

ESSTRA_SECTION_NAME = '.esstra'
ESSTRA_EXTRACTED_DATA_FILE = 'extracted_info.txt'
ESSTRA_EXTRACTED_MULTI_DATA_FILE = 'extracted_multi_info.txt'


def check_esstra_section_exists(binary_file, section_name):
    '''Check if esstra section exists in the generated binary file'''
    cmd = f'readelf -S {binary_file} | fgrep -q \'{section_name}\''
    _, _, return_code = run_command(cmd)
    return return_code == 0


@pytest.mark.core_test(serial='01')
def test_core_plugin_installed(get_esstra_so_link_paths):
    '''Test to verify if plugin is installed

    Test Steps:
        1) Check if `esstra_installed_path` exists.

    Expected Behaviour:
        `assert Path(esstra_installed_path).exists()` should return True
    '''
    esstra_installed_path, esstra_installed_link = get_esstra_so_link_paths
    # Verify plugin exists
    assert Path(esstra_installed_path).exists(
    ), f'Plugin not found at {esstra_installed_path}'


@pytest.mark.core_test(serial='02')
def test_core_section_exists_with_plugin(setup_test_files):
    '''Test to verify if the `ESSTRA_SECTION_NAME` exists in the binary

    Test Steps:
        Use readelf to get binary details and check if it has
        `ESSTRA_SECTION_NAME`.

    Expected Behaviour:
        Function `check_esstra_section_exists` should return True.
    '''
    binary = setup_test_files['with_metadata']

    # Check if section exists
    section_exists = check_esstra_section_exists(binary, ESSTRA_SECTION_NAME)
    assert section_exists, (f'Section {ESSTRA_SECTION_NAME} not found in '
                            'binary compiled with plugin')


@pytest.mark.core_test(serial='03')
def test_core_section_not_exists_without_plugin(setup_test_files):
    '''Test to verify section doesn't exist in the binary compiled
       without plugin.

    Test Steps:
        Use readelf to get binary details and check if it has
        `ESSTRA_SECTION_NAME`.

    Expected Behaviour:
        Function `check_esstra_section_exists` should return False.
    '''
    binary = setup_test_files['without_plugin']
    # Check if section exists (should not)
    section_exists = check_esstra_section_exists(binary, ESSTRA_SECTION_NAME)
    assert not section_exists, (f'Section {ESSTRA_SECTION_NAME} found in '
                                'binary compiled without plugin')


@pytest.mark.core_test(serial='04')
def test_esstra_section_content(setup_test_files, tmp_path):
    '''Test to examine the esstra section content

    Test Steps:
        1) Use objcopy to dump esstra section data in a txt file
        2) Check if esstra checksum algorithm(SHA1) exist in the txt file
        3) Check if expected source file exist in the txt file

    Expected Behaviour:
        Esstra checksum algorithm and expected source file present in txt file
    '''
    binary = setup_test_files['with_metadata']
    extracted_file = tmp_path / ESSTRA_EXTRACTED_DATA_FILE
    cmd = (f'objcopy --dump-section {ESSTRA_SECTION_NAME}='
           f'{extracted_file} {binary}')
    _, stderr, return_code = run_command(cmd)
    assert return_code == 0, 'Extraction of esstra section data failed'

    # Read the file content
    file_content = None
    with open(extracted_file, 'rb') as fd:
        file_content = fd.read()
    assert b'SHA1:' in file_content
    assert b'simple.c' in file_content


@pytest.mark.core_test(serial='05')
def test_multi_file_compilation(setup_test_files):
    '''Test to verify plugin works with multiple source files

    Test Steps:
        1) Compile multiple source files with esstra plugin
        2) Check if esstra section exists

    Expected Behaviour:
        Function `check_esstra_section_exists` should return True.
    '''

    # Check if section exists
    binary = setup_test_files['multi_source_binary_with_metadata']
    section_exists = check_esstra_section_exists(binary, ESSTRA_SECTION_NAME)
    assert section_exists, (f'Section {ESSTRA_SECTION_NAME} not found '
                            'in multi source binary')


@pytest.mark.core_test(serial='06')
def test_multi_source_files(setup_test_files, tmp_path):
    '''Test to verify if multiple source filenames exist in the binary
       generated using multiple source files

    Test Steps:
        1) Use objcopy to dump esstra section data in a txt file
        2) Check if expected source files exist in the txt file

    Expected Behaviour:
        Esstra expected source files present in txt file
    '''

    binary = setup_test_files['multi_source_binary_with_metadata']
    extracted_file = tmp_path / ESSTRA_EXTRACTED_MULTI_DATA_FILE
    cmd = (f'objcopy --dump-section {ESSTRA_SECTION_NAME}='
           f'{extracted_file} {binary}')
    _, stderr, return_code = run_command(cmd)
    assert return_code == 0, 'Extraction of esstra section data failed'

    # Read the file content
    file_content = None
    with open(extracted_file, 'rb') as fd:
        file_content = fd.read()
    # Test the file data
    assert b'main.c' in file_content
    assert b'helper.c' in file_content


@pytest.mark.core_test(serial='07')
def test_with_spec_installed(setup_test_files, test_initial_setup, tmp_path):
    '''Test with spec file installation, without explicitly specifying
       the plugin.

    Test Steps:
        1) Install the spec file into a temporary directory
        2) Compile with the spec file, without specifying the plugin
        3) Check if Esstra section exists in the generated binary

    Expected Behaviour:
        Esstra Section should exist in the binary
    '''
    specs = tmp_path / 'specs'
    run_command(f'make install-specs PREFIX={test_initial_setup} '
                f'SPECFILE={specs}',
                step_name="Installing spec file", fail_on_error=True)

    source = 'test_binaries/simple.c'
    binary = tmp_path / 'binary_spec_test'
    run_command(f'gcc -specs={specs} {source} -o {binary}',
                step_name="Compiling with spec file", fail_on_error=True)

    # Check if section exists (it should)
    section_exists = check_esstra_section_exists(binary, ESSTRA_SECTION_NAME)
    assert section_exists, (f'Section {ESSTRA_SECTION_NAME} not found in '
                            'binary compiled with spec file')


@pytest.mark.core_test(serial='08')
def test_with_spec_uninstalled(setup_test_files, tmp_path):
    '''Test with spec uninstalled and without the plugin.

    Test Steps:
        1) Uninstall the spec file
        2) Compile without the plugin
        3) Check if Esstra section exists in the generated binary

    Expected Behaviour:
        The spec file is removed, and Esstra Section should not exist in
        the binary
    '''
    specs = tmp_path / 'specs'
    specs.touch()
    run_command(f'make uninstall-specs SPECFILE={specs}',
                step_name="Uninstalling spec file", fail_on_error=True)
    assert not specs.exists()

    source = 'test_binaries/simple.c'
    binary = tmp_path / 'binary_without_spec_test'
    run_command(f'gcc {source} -o {binary}',
                step_name="Compiling without spec file", fail_on_error=True)

    # Check if section exists (it should not)
    section_exists = check_esstra_section_exists(binary, ESSTRA_SECTION_NAME)
    assert not section_exists, (f'Unexpected: Section {ESSTRA_SECTION_NAME} '
                                'found in binary compiled without plugin')


@pytest.mark.core_test(serial='09')
def test_core_records_all_files(source_tree, get_esstra_so_link_paths,
                                tmp_path):
    '''Test to verify that exactly the files used are recorded, each with
       its own SHA1

    Test Steps:
        1) Compile multiple source files, without ESSTRA Link
        2) Compare the recorded files with the output of `gcc -M`
        3) Compare each recorded SHA1 with the one calculated from the file

    Expected Behaviour:
        No file is missing, no extra file is recorded, and all SHA1 values
        are correct
    '''
    core, _ = get_esstra_so_link_paths
    run_command(f'cd {source_tree} && '
                f'gcc -fplugin={core} main.c helper.c -o app',
                step_name="Compiling", fail_on_error=True)

    documents = read_metadata(source_tree / 'app', tmp_path)
    recorded = [Path(document['Headers']['InputFileName']).name
                for document in documents]
    assert recorded == ['main.c', 'helper.c']

    for source, document in zip(recorded, documents):
        stdout, _, _ = run_command(f'cd {source_tree} && gcc -M {source}',
                                   step_name="Listing used files",
                                   fail_on_error=True)
        used = stdout.split(':', 1)[1].replace('\\\n', ' ').split()
        expected = {str((source_tree / name).resolve()) for name in used}
        files = list_files([document])
        assert {f'{directory}/{name}' for directory, name, _ in files} \
            == expected
        for directory, name, sha1 in files:
            content = Path(directory, name).read_bytes()
            assert sha1 == hashlib.sha1(content).hexdigest(), name


@pytest.mark.core_test(serial='10')
def test_core_checksum_option(source_tree, get_esstra_so_link_paths,
                              tmp_path):
    '''Test to verify the checksums added by the `checksum` option

    Test Steps:
        1) Compile with `-fplugin-arg-esstracore-checksum=md5,sha256`
        2) Compare each recorded value with the one calculated from the file

    Expected Behaviour:
        MD5 and SHA256 are recorded in addition to SHA1, and all values are
        correct
    '''
    core, _ = get_esstra_so_link_paths
    run_command(f'cd {source_tree} && gcc -fplugin={core} '
                '-fplugin-arg-esstracore-checksum=md5,sha256 '
                '-c main.c -o main.o',
                step_name="Compiling", fail_on_error=True)

    document, = read_metadata(source_tree / 'main.o', tmp_path)
    for entry in document['SourceFiles']:
        for info in entry['Files']:
            content = Path(entry['Directory'], info['File']).read_bytes()
            assert info == {
                'File': info['File'],
                'MD5': hashlib.md5(content).hexdigest(),
                'SHA1': hashlib.sha1(content).hexdigest(),
                'SHA256': hashlib.sha256(content).hexdigest(),
            }


@pytest.mark.core_test(serial='11')
def test_core_file_prefix_map(source_tree, get_esstra_so_link_paths,
                              tmp_path):
    '''Test to verify the `file-prefix-map` option of ESSTRA Core

    Test Steps:
        1) Compile with and without the option that replaces the path of the
           source tree
        2) Compare the recorded directories

    Expected Behaviour:
        Only the directories in the source tree are replaced
    '''
    core, _ = get_esstra_so_link_paths
    run_command(f'cd {source_tree} && '
                f'gcc -fplugin={core} -c main.c -o plain.o && '
                f'gcc -fplugin={core} '
                f'-fplugin-arg-esstracore-file-prefix-map={source_tree}:/x '
                '-c main.c -o mapped.o',
                step_name="Compiling", fail_on_error=True)

    plain = list_files(read_metadata(source_tree / 'plain.o', tmp_path))
    mapped = list_files(read_metadata(source_tree / 'mapped.o', tmp_path))
    assert mapped != plain
    assert [(Path(directory, name), sha1)
            for directory, name, sha1 in mapped] == [
        (Path(directory.replace(str(source_tree), '/x'), name), sha1)
        for directory, name, sha1 in plain]


@pytest.mark.core_test(serial='11')
def test_core_file_prefix_map_partial_name(source_tree,
                                           get_esstra_so_link_paths, tmp_path):
    '''Test to verify that `file-prefix-map` matches whole directory names

    Test Steps:
        1) Compile with a rule whose prefix ends in the middle of the name of
           the directory 'inc'
        2) Check the recorded directories

    Expected Behaviour:
        The directory 'inc' is not replaced
    '''
    core, _ = get_esstra_so_link_paths
    run_command(f'cd {source_tree} && gcc -fplugin={core} '
                f'-fplugin-arg-esstracore-file-prefix-map={source_tree}/in:/x '
                '-c main.c -o main.o',
                step_name="Compiling", fail_on_error=True)

    files = list_files(read_metadata(source_tree / 'main.o', tmp_path))
    directories = {directory for directory, _, _ in files}
    assert str(source_tree / 'inc') in directories
    assert not any(directory.startswith('/x') for directory in directories)


@pytest.mark.core_test(serial='11')
def test_core_file_prefix_map_trailing_slash(source_tree,
                                             get_esstra_so_link_paths,
                                             tmp_path):
    '''Test to verify that a prefix ending in `/` still matches

    Test Steps:
        1) Compile with a rule whose prefix ends in `/`
        2) Check the recorded directories

    Expected Behaviour:
        The directory 'inc' is replaced
    '''
    core, _ = get_esstra_so_link_paths
    run_command(f'cd {source_tree} && gcc -fplugin={core} '
                f'-fplugin-arg-esstracore-file-prefix-map={source_tree}/:/x/ '
                '-c main.c -o main.o',
                step_name="Compiling", fail_on_error=True)

    files = list_files(read_metadata(source_tree / 'main.o', tmp_path))
    directories = {directory for directory, _, _ in files}
    assert '/x/inc' in directories


@pytest.mark.core_test(serial='12')
def test_core_metadata_format(source_tree, get_esstra_so_link_paths,
                              tmp_path):
    '''Test to verify the format of the metadata

    Test Steps:
        1) Compile with all checksum algorithms enabled
        2) Compare the metadata with the expected text

    Expected Behaviour:
        The names, order, and nesting of the fields are those of the data
        format version written in the metadata
    '''
    core, _ = get_esstra_so_link_paths
    run_command(f'cd {source_tree} && gcc -nostdinc -fplugin={core} '
                '-fplugin-arg-esstracore-checksum=md5,sha256 '
                '-c helper.c -o helper.o',
                step_name="Compiling", fail_on_error=True)

    document, = read_metadata(source_tree / 'helper.o', tmp_path)
    version = document['Headers']['ToolVersion']
    source = (source_tree / 'helper.c').read_bytes()
    header = (source_tree / 'inc/util.h').read_bytes()
    assert yaml.safe_dump(document, sort_keys=False) == f'''\
Headers:
  ToolName: ESSTRA Core
  ToolVersion: {version}
  DataFormatVersion: 0.2.0
  InputFileName: helper.c
SourceFiles:
- Directory: {source_tree}
  Files:
  - File: helper.c
    MD5: {hashlib.md5(source).hexdigest()}
    SHA1: {hashlib.sha1(source).hexdigest()}
    SHA256: {hashlib.sha256(source).hexdigest()}
- Directory: {source_tree}/inc
  Files:
  - File: util.h
    MD5: {hashlib.md5(header).hexdigest()}
    SHA1: {hashlib.sha1(header).hexdigest()}
    SHA256: {hashlib.sha256(header).hexdigest()}
'''


@pytest.mark.core_test(serial='13')
def test_core_changes_only_metadata(source_tree, get_esstra_so_link_paths):
    '''Test to verify that ESSTRA changes nothing but the metadata

    Test Steps:
        1) Build the same program without ESSTRA, with ESSTRA Core, and with
           both ESSTRA Core and ESSTRA Link
        2) Remove the metadata and compare the binaries

    Expected Behaviour:
        The binaries are identical. The build ID is disabled, because it is
        calculated from the whole binary including the metadata
    '''
    core, link = get_esstra_so_link_paths
    binaries = []
    for options in ('', f'-fplugin={core}',
                    f'-fplugin={core} -Wl,-plugin={link}'):
        run_command(f'cd {source_tree} && '
                    f'gcc -O2 -Wl,--build-id=none {options} '
                    'main.c helper.c -o app && '
                    f'objcopy --remove-section {ESSTRA_SECTION_NAME} app',
                    step_name="Building", fail_on_error=True)
        binaries.append((source_tree / 'app').read_bytes())
    plain, with_core, with_link = binaries
    assert with_core == plain
    assert with_link == plain


@pytest.mark.core_test(serial='14')
@pytest.mark.parametrize('options, expected', [
    ('', []),
    ('verbose', ['path added']),
    ('debug', ['path added', 'debug mode enabled']),
    ('debug=1', ['path added', 'debug mode enabled']),
    ('debug=0', []),
    ('verbose silent', []),
])
def test_core_message_options(source_tree, get_esstra_so_link_paths,
                              options, expected):
    '''Test to verify the options that control messages

    Test Steps:
        1) Compile with the options
        2) Check which kinds of messages are displayed

    Expected Behaviour:
        `verbose` displays information, `debug` also displays debug messages,
        and nothing is displayed otherwise
    '''
    core, _ = get_esstra_so_link_paths
    arguments = ' '.join(f'-fplugin-arg-esstracore-{option}'
                         for option in options.split())
    _, stderr, _ = run_command(
        f'cd {source_tree} && '
        f'gcc -fplugin={core} {arguments} -c helper.c -o helper.o',
        step_name="Compiling", fail_on_error=True)
    assert [message for message in ('path added', 'debug mode enabled')
            if message in stderr] == expected
    assert bool(stderr) == bool(expected)


@pytest.mark.core_test(serial='15')
@pytest.mark.parametrize('options, expected', [
    ('unknown', 'unknown option'),
    ('checksum=unknown', 'not supported'),
    ('file-prefix-map=/a', 'must contain'),
    ('file-prefix-map=:/b', 'both sides'),
    ('file-prefix-map=/a:', 'both sides'),
    ('file-prefix-map=/a:/b:/c', 'only a single'),
    ('silent unknown', None),
    ('silent show-error unknown', 'unknown option'),
])
def test_core_invalid_options(source_tree, get_esstra_so_link_paths,
                              options, expected):
    '''Test to verify that invalid options are rejected

    Test Steps:
        1) Compile with the options
        2) Check the return code, the error message, and the output file

    Expected Behaviour:
        Compilation fails without creating the output file. The reason is
        displayed unless `silent` is specified without `show-error`
    '''
    core, _ = get_esstra_so_link_paths
    arguments = ' '.join(f'-fplugin-arg-esstracore-{option}'
                         for option in options.split())
    _, stderr, return_code = run_command(
        f'cd {source_tree} && '
        f'gcc -fplugin={core} {arguments} -c helper.c -o helper.o')
    assert return_code != 0
    assert not (source_tree / 'helper.o').exists()
    if expected is None:
        assert '[ESSTRA Core]' not in stderr
    else:
        assert expected in stderr


def swap_fields(text):
    '''Swap the positions of main_input_basename and main_input_filename'''
    return (text.replace('x_main_input_basename;', 'x_swapped;')
                .replace('x_main_input_filename;', 'x_main_input_basename;')
                .replace('x_swapped;', 'x_main_input_filename;'))


@pytest.fixture
def build_core_with_header(tmp_path):
    '''Return a function to build ESSTRA Core with a modified GCC header

    This simulates a plugin built for another build of GCC, without
    installing it.
    '''
    def build(header, modify):
        stdout, _, _ = run_command('g++ -print-file-name=plugin',
                                   fail_on_error=True)
        plugin_dir = tmp_path / 'plugin'
        shutil.copytree(stdout.strip(), plugin_dir)
        path = plugin_dir / 'include' / header
        original = path.read_text()
        modified = modify(original)
        assert modified != original
        path.chmod(0o644)
        path.write_text(modified)

        for name in ('core', 'third-party'):
            shutil.copytree(ESSTRA_ROOT / name, tmp_path / name,
                            ignore=shutil.ignore_patterns('*.so', '.git'))
        run_command(f'make -C {tmp_path}/core PLUGIN_INCLUDE_DIR={plugin_dir}',
                    step_name="Building ESSTRA Core", fail_on_error=True)
        return tmp_path / 'core' / ESSTRA_FILE_NAME

    return build


@pytest.mark.core_test(serial='16')
def test_works_after_gcc_package_update(build_core_with_header, source_tree,
                                        get_esstra_so_link_paths, tmp_path):
    '''Test to verify that ESSTRA Core works after a GCC package update

    Test Steps:
        1) Build ESSTRA Core for GCC with a different version string, date,
           and configuration
        2) Compile the same file with it and with the normal one
        3) Compare the metadata

    Expected Behaviour:
        The metadata are the same
    '''
    def change_version(text):
        return (re.sub(r'(basever\[\] = )"[^"]*"', r'\1"0.0.1"', text)
                .replace('datestamp[] = "', 'datestamp[] = "1')
                .replace('configuration_arguments}', '"--target=other"}'))

    updated = build_core_with_header('plugin-version.h', change_version)
    core, _ = get_esstra_so_link_paths
    for name, plugin in (('normal', core), ('updated', updated)):
        run_command(f'cd {source_tree} && '
                    f'gcc -fplugin={plugin} -c main.c -o {name}.o',
                    step_name=f"Compiling with {name}", fail_on_error=True)
    assert (read_metadata(source_tree / 'updated.o', tmp_path)
            == read_metadata(source_tree / 'normal.o', tmp_path))


@pytest.mark.core_test(serial='17')
@pytest.mark.parametrize('source, header, modify', [
    pytest.param('main.c', 'options.h',
                 lambda text: text.replace('  const char * x_aux_base_name;\n',
                                           '', 1),
                 id='field-removed'),
    pytest.param('$PWD/main.c', 'options.h',
                 lambda text: text.replace('  const char * x_main_input_',
                                           '  const char * x_added;\n'
                                           '  const char * x_main_input_', 1),
                 id='field-shifted'),
    pytest.param('$PWD/main.c', 'options.h', swap_fields, id='fields-swapped'),
    pytest.param('main.c', 'plugin.def',
                 lambda text: text.replace('DEFEVENT (PLUGIN_INCLUDE_FILE)',
                                           'DEFEVENT (PLUGIN_ADDED)\n'
                                           'DEFEVENT (PLUGIN_INCLUDE_FILE)'),
                 id='event-added'),
])
def test_incompatible_gcc_rejected(build_core_with_header, source_tree,
                                   source, header, modify):
    '''Test to verify that ESSTRA Core rejects GCC it cannot read correctly

    Test Steps:
        1) Build ESSTRA Core for GCC with a different layout of the options
           or different numbers of the plugin events
        2) Compile a file with it

    Expected Behaviour:
        The compilation fails and the versions of GCC are reported, instead of
        embedding wrong metadata
    '''
    plugin = build_core_with_header(header, modify)
    _, stderr, returncode = run_command(
        f'cd {source_tree} && gcc -fplugin={plugin} -c {source}')
    stdout, version_info, _ = run_command('gcc -dumpfullversion && gcc -v',
                                          fail_on_error=True)
    target = re.search(r'--target=(\S+)', version_info)
    gcc = (rf'GCC {re.escape(stdout.strip())} \d+'
           + (re.escape(f' ({target[1]})') if target else ''))
    assert returncode != 0
    assert re.search(f'version mismatch: built for {gcc}, running on {gcc}\n',
                     stderr)
    assert 'see "After Updating GCC" in README.md of ESSTRA' in stderr
    assert not (source_tree / 'main.o').exists()


@pytest.mark.core_test(serial='18')
def test_source_from_stdin(source_tree, get_esstra_so_link_paths, tmp_path):
    '''Test to verify that source code is read from the standard input

    Test Steps:
        1) Compile source code given from the standard input with `gcc`, and
           with the compiler proper without any file name

    Expected Behaviour:
        Both succeed, and the input file name is "<stdin>"
    '''
    core, _ = get_esstra_so_link_paths
    for command in ('gcc -xc -S -', '$(gcc -print-prog-name=cc1) -quiet'):
        run_command(f'cd {source_tree} && echo "int a;" | '
                    f'{command} -fplugin={core} -o a.s && gcc -c a.s',
                    step_name="Compiling", fail_on_error=True)
        metadata = read_metadata(source_tree / 'a.o', tmp_path)
        assert metadata[0]['Headers']['InputFileName'] == '<stdin>'
