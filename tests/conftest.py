# SPDX-FileCopyrightText: Copyright 2024-2026 Sony Group Corporation
# SPDX-License-Identifier: MIT

import os
import shlex
import shutil
import subprocess

import pytest
import yaml

from pathlib import Path

ESSTRA_ROOT = Path(__file__).resolve().parent.parent
TEST_DIR = 'test_binaries'
ESSTRA_FILE_NAME = 'esstracore.so'
ESSTRA_LINK_NAME = 'esstralink.so'


def run_command(cmd, step_name=None, fail_on_error=False):
    '''Run a shell command and return stdout, stderr, and return code.

    Args:
        cmd: The shell command to run.
        step_name: Optional name for the step (used in failure message).
        fail_on_error: If True, calls pytest.fail() on non-zero return code.
    '''
    result = subprocess.run(
        cmd,
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if fail_on_error and result.returncode != 0:
        pytest.fail(
            f"{step_name or 'Command'} failed\n"
            f"Command: {cmd}\n"
            f"Return code: {result.returncode}\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )

    return result.stdout, result.stderr, result.returncode


@pytest.fixture(scope='session')
def get_esstra_so_link_paths(test_initial_setup):
    '''Fetch esstra installed path'''
    stdout, _, _ = run_command('g++ -dumpmachine && g++ -dumpversion',
                               step_name="Fetching ESSTRA install directory",
                               fail_on_error=True)
    gcc_arch, gcc_major_version = stdout.split()

    install_dir = (test_initial_setup / 'lib' / 'gcc' / gcc_arch
                   / gcc_major_version / 'plugin')
    installed_file = install_dir / ESSTRA_FILE_NAME
    installed_link = install_dir / ESSTRA_LINK_NAME

    if not installed_file.exists():
        pytest.fail(f"ESSTRA plugin not found: {installed_file}")

    if not installed_link.exists():
        pytest.fail(f"ESSTRA linker plugin not found: {installed_link}")

    return str(installed_file), str(installed_link)


def compile_with_plugin(esstra_paths, source_file,
                        output_file,
                        fail_on_error=False):
    '''Compile a source file with the ESSTRA plugin'''
    esstra_installed_path, esstra_installed_link = esstra_paths
    cmd = (f'gcc -fplugin={esstra_installed_path}'
           f' -Wl,-plugin={esstra_installed_link}'
           f' {source_file} -o {output_file}')

    if fail_on_error:
        return run_command(cmd,
                           step_name=f"Compiling {source_file} with plugin",
                           fail_on_error=True)
    return run_command(cmd)


def compile_without_plugin(source_file, output_file, fail_on_error=False):
    '''Compile a source file without the ESSTRA plugin'''
    cmd = f'gcc {source_file} -o {output_file}'
    if fail_on_error:
        return run_command(cmd,
                           step_name=f"Compiling {source_file} without plugin",
                           fail_on_error=True)
    return run_command(cmd)


def read_metadata(binary, work_dir):
    '''Return the metadata documents embedded in a binary.

    The section is dumped with objcopy from a copy of the binary, so the
    result does not depend on ESSTRA Utility and the binary is not modified.
    '''
    copied = work_dir / 'read_metadata.bin'
    dumped = work_dir / 'read_metadata.yaml'
    shutil.copy(binary, copied)
    run_command(f'objcopy --dump-section .esstra={dumped} {copied}',
                step_name=f"Dumping metadata of {binary}",
                fail_on_error=True)
    return list(yaml.safe_load_all(dumped.read_text()))


def list_files(documents):
    '''Return (directory, file name, SHA1) of all files in the documents.'''
    return [(entry['Directory'], info['File'], info['SHA1'])
            for document in documents
            for entry in document['SourceFiles']
            for info in entry['Files']]


@pytest.fixture
def source_tree(tmp_path):
    '''Create a small project whose headers are easy to mix up

    'inc/util.h' and 'sub/util.h' have the same name but different contents.
    'inc/one.h' and 'sub/two.h' have different names but the same contents.
    '''
    root = tmp_path / 'src'
    sources = {
        'inc/util.h': 'static inline int f1(void) { return 1; }\n',
        'sub/util.h': 'static inline int f2(void) { return 2; }\n',
        'inc/one.h': '#define SAME 1\n',
        'sub/two.h': '#define SAME 1\n',
        'main.c': ('#include <stdio.h>\n'
                   '#include "inc/util.h"\n'
                   '#include "sub/util.h"\n'
                   '#include "inc/one.h"\n'
                   '#include "sub/two.h"\n'
                   'int g(void);\n'
                   'int main(void) {\n'
                   '    printf("%d\\n", f1() + f2() + g());\n'
                   '    return 0;\n'
                   '}\n'),
        'helper.c': ('#include "inc/util.h"\n'
                     'int g(void) { return f1(); }\n'),
    }
    for name, content in sources.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return root


@pytest.fixture(scope='session', autouse=True)
def test_initial_setup(tmp_path_factory):
    '''Build ESSTRA and install it into a temporary directory'''
    prefix = tmp_path_factory.mktemp('esstra')
    bin_dir = prefix / 'bin'
    bin_dir.mkdir()

    # Ignore the spec file that may enable the ESSTRA already installed
    specs = prefix / 'default.specs'
    run_command(f'gcc -dumpspecs > {specs}', step_name="Dumping specs",
                fail_on_error=True)
    for name in ('gcc', 'g++'):
        path = shutil.which(name)
        assert path, f'{name} not found'
        compiler = shlex.quote(path)
        wrapper = bin_dir / name
        wrapper.write_text(f'#!/bin/sh\nexec {compiler} -specs={specs} "$@"\n')
        wrapper.chmod(0o755)

    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(ESSTRA_ROOT)
        patch.setenv('PATH', f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        patch.delenv('DESTDIR', raising=False)

        run_command('make clean', step_name="Initial cleanup",
                    fail_on_error=True)
        run_command(f'make && make install PREFIX={prefix}',
                    step_name="Build/install", fail_on_error=True)

        yield prefix

        run_command('make clean', step_name="Final cleanup",
                    fail_on_error=True)


@pytest.fixture(scope='module')
def generate_test_files(get_esstra_so_link_paths):
    '''Setup test environment - create test files and directories'''
    # Create a test directory as a Path object once
    test_dir = Path(TEST_DIR)
    test_dir.mkdir(exist_ok=True)

    # Use the Path object for file operations
    simple_c = test_dir / 'simple.c'
    helper_c = test_dir / 'helper.c'
    main_c = test_dir / 'main.c'
    nolicense_c = test_dir / 'nolicense.c'
    simple_spdx = test_dir / 'simple.spdx'
    nolicense_spdx = test_dir / 'nolicense.spdx'
    main_spdx = test_dir / 'main.spdx'
    helper_spdx = test_dir / 'helper.spdx'


    # Create a simple C file for testing
    with open(simple_c, 'w') as f:
        f.write('''
        // SPDX-FileCopyrightText: Copyright 2024-2025 Sony Group Corporation
        // SPDX-License-Identifier: MIT
        // NOTICE: THE LICENSE STATEMENT ABOVE IS JUST FOR DEMONSTRATION.

        #include <stdio.h>
        int main() {
            printf("Hello, ESSTRA!\\n");
            return 0;
        }
        ''')

    with open(main_c, 'w') as f:
        f.write('''
        // SPDX-FileCopyrightText: Copyright 2024-2025 Sony Group Corporation
        // SPDX-License-Identifier: Apache-2.0
        // NOTICE: THE LICENSE STATEMENT ABOVE IS JUST FOR DEMONSTRATION.

        #include <stdio.h>
        extern void helper_function();
        int main() {
            printf("Main function\\n");
            helper_function();
            return 0;
        }
        ''')

    with open(helper_c, 'w') as f:
        f.write('''
        // SPDX-FileCopyrightText: Copyright 2024-2025 Sony Group Corporation
        // SPDX-License-Identifier: Apache-2.0
        // NOTICE: THE LICENSE STATEMENT ABOVE IS JUST FOR DEMONSTRATION.

        #include <stdio.h>
        void helper_function() {
            printf("Helper function\\n");
        }
        ''')

    with open(nolicense_c, 'w') as f:
        f.write('''

        #include <stdio.h>
        int main() {
            printf("Hello, ESSTRA!\\n");
            return 0;
        }
        ''')

    with open(nolicense_spdx, 'w') as f:
        f.write('''SPDXVersion: SPDX-2.3
##-------------------------
## Package Information
##-------------------------


PackageName: nolicense.c
PackageFileName: nolicense.c
SPDXID: SPDXRef-upload97
PackageDownloadLocation: NOASSERTION
FilesAnalyzed: true
PackageVerificationCode: da39a3ee5e6b4b0d3255bfef95601890afd80709
PackageChecksum: SHA1: be4e3a6024a982e153d46965565779faf8d7851c
PackageChecksum: SHA256: 913e9d935c3315b68f51d6fbc25f4264b7d17d3b216ace1ee7e29ebb4b63ffa1
PackageChecksum: MD5: 221e380183e638de1868c78afadd2064
PackageLicenseConcluded: NOASSERTION
PackageLicenseDeclared: NOASSERTION
PackageLicenseComments: <text> licenseInfoInFile determined by Scanners:
 - nomos ("4.5.1".9197d3)
 - monk ("4.5.1".9197d3)
 - ojo ("4.5.1".9197d3) </text>
PackageLicenseInfoFromFiles: NOASSERTION
PackageCopyrightText: NOASSERTION

Relationship: SPDXRef-DOCUMENT DESCRIBES SPDXRef-upload97


##--------------------------
## File Information
##--------------------------

##File

FileName: nolicense.c
SPDXID: SPDXRef-item963255
FileChecksum: SHA1: be4e3a6024a982e153d46965565779faf8d7851c
FileChecksum: SHA256: 913e9d935c3315b68f51d6fbc25f4264b7d17d3b216ace1ee7e29ebb4b63ffa1
FileChecksum: MD5: 221e380183e638de1868c78afadd2064
LicenseConcluded: NOASSERTION
LicenseInfoInFile: NOASSERTION
FileCopyrightText: NOASSERTION



##-------------------------
## License Information
##-------------------------
''')

    with open(simple_spdx, 'w') as f:
        f.write('''SPDXVersion: SPDX-2.3
PackageName: simple.c
PackageFileName: simple.c
SPDXID: SPDXRef-upload91
PackageDownloadLocation: NOASSERTION
FilesAnalyzed: true
PackageVerificationCode: 3cf26fdbf3598ff70852d561e42b485dcd46a083
PackageChecksum: SHA1: c8a4dfa5aac5fe929f61d9a9f9b0b77aff5798a6
PackageChecksum: SHA256: 60cd085631a2b5d8b78ef3610bfe4ee686622387a632ec460bf36ccd314c1594
PackageChecksum: MD5: e1b21bc57d8a9c2103526982bf27243e
PackageLicenseConcluded: NOASSERTION
PackageLicenseDeclared: NOASSERTION
PackageLicenseComments: <text> licenseInfoInFile determined by Scanners:
 - nomos ("4.5.1".9197d3)
 - monk ("4.5.1".9197d3)
 - ojo ("4.5.1".9197d3) </text>
PackageLicenseInfoFromFiles: NOASSERTION
PackageCopyrightText: NOASSERTION

Relationship: SPDXRef-DOCUMENT DESCRIBES SPDXRef-upload91


##--------------------------
## File Information
##--------------------------

##File

FileName: simple.c
SPDXID: SPDXRef-item963244
FileChecksum: SHA1: 0129aec9d2a42cfab11ddb7047826c8251e345af
FileChecksum: SHA256: d50970670ecd19dc8d0e63ada977b526206bbffe947fa4ddb994a6212131e068
FileChecksum: MD5: 8bbb37408d7931e064b20ff8e4a28db2
LicenseConcluded: MIT

LicenseInfoInFile: MIT
FileCopyrightText: <text> Copyright 2024-2025 Sony Group Corporation SPDX-License-Identifier: MIT NOTICE: THE LICENSE STATEMENT ABOVE IS JUST FOR DEMONSTRATION. </text>



##-------------------------
## License Information
##-------------------------
''')

    with open(main_spdx, 'w') as f:
        f.write('''SPDXVersion: SPDX-2.3
DataLicense: CC0-1.0

##-------------------------
## Document Information
##-------------------------

DocumentNamespace: http://ea44739a46f5/repo/SPDX2TV_main.c.spdx
DocumentName: /srv/fossology/repository/report
SPDXID: SPDXRef-DOCUMENT

##-------------------------
## Creation Information
##-------------------------

Creator: Tool: fossology-4.5.1
Creator: Person: fossy (y)
CreatorComment: <text>
This document was created using license information and a generator from Fossology.
</text>
Created: 2026-06-16T15:42:36Z
LicenseListVersion: 3.22

##-------------------------
## Package Information
##-------------------------


PackageName: main.c
PackageFileName: main.c
SPDXID: SPDXRef-upload96
PackageDownloadLocation: Apache-2.0
FilesAnalyzed: true
PackageVerificationCode: da39a3ee5e6b4b0d3255bfef95601890afd80709
PackageChecksum: SHA1: 07b524056efbe8eedd7ec4eafb6cafa5daf3f365
PackageChecksum: SHA256: 0332844aaeef01a61200238afaf0a12fb133b54f1101da72bd4ea0f81d76fb8a
PackageChecksum: MD5: b18dd198ca0be355f1bf595e83525c3c
PackageLicenseConcluded: Apache-2.0
PackageLicenseDeclared: Apache-2.0
PackageLicenseComments: <text> licenseInfoInFile determined by Scanners:
 - nomos ("4.5.1".9197d3)
 - monk ("4.5.1".9197d3)
 - ojo ("4.5.1".9197d3) </text>
PackageLicenseInfoFromFiles: Apache-2.0
PackageCopyrightText: Apache-2.0

Relationship: SPDXRef-DOCUMENT DESCRIBES SPDXRef-upload96


##--------------------------
## File Information
##--------------------------

##File

FileName: main.c
SPDXID: SPDXRef-item963254
FileChecksum: SHA1: 07b524056efbe8eedd7ec4eafb6cafa5daf3f365
FileChecksum: SHA256: 0332844aaeef01a61200238afaf0a12fb133b54f1101da72bd4ea0f81d76fb8a
FileChecksum: MD5: b18dd198ca0be355f1bf595e83525c3c
LicenseConcluded: Apache-2.0

LicenseInfoInFile: Apache-2.0
FileCopyrightText: <text> Copyright 2024-2025 Sony Group Corporation SPDX-License-Identifier: Apache-2.0 NOTICE: THE LICENSE STATEMENT ABOVE IS JUST FOR DEMONSTRATION. </text>



##-------------------------
## License Information
##-------------------------
''')

    with open(helper_spdx, 'w') as f:
        f.write('''SPDXVersion: SPDX-2.3
DataLicense: CC0-1.0

##-------------------------
## Document Information
##-------------------------

DocumentNamespace: http://ea44739a46f5/repo/SPDX2TV_helper.c.spdx
DocumentName: /srv/fossology/repository/report
SPDXID: SPDXRef-DOCUMENT

##-------------------------
## Creation Information
##-------------------------

Creator: Tool: fossology-4.5.1
Creator: Person: fossy (y)
CreatorComment: <text>
This document was created using license information and a generator from Fossology.
</text>
Created: 2026-06-16T15:42:56Z
LicenseListVersion: 3.22

##-------------------------
## Package Information
##-------------------------


PackageName: helper.c
PackageFileName: helper.c
SPDXID: SPDXRef-upload94
PackageDownloadLocation: Apache-2.0
FilesAnalyzed: true
PackageVerificationCode: da39a3ee5e6b4b0d3255bfef95601890afd80709
PackageChecksum: SHA1: 027e8dfe742b4d3f5247b055a360ee356e7e4ee6
PackageChecksum: SHA256: f1b09093cb3bbc138ccc10669c1d6c0c890e01b0bc5ed59164d3f464bb4b48fa
PackageChecksum: MD5: 945bf576468e850f91738a41eab455df
PackageLicenseConcluded: Apache-2.0
PackageLicenseDeclared: Apache-2.0
PackageLicenseComments: <text> licenseInfoInFile determined by Scanners:
 - nomos ("4.5.1".9197d3)
 - monk ("4.5.1".9197d3)
 - ojo ("4.5.1".9197d3) </text>
PackageLicenseInfoFromFiles: Apache-2.0
PackageCopyrightText: Apache-2.0

Relationship: SPDXRef-DOCUMENT DESCRIBES SPDXRef-upload94


##--------------------------
## File Information
##--------------------------

##File

FileName: helper.c
SPDXID: SPDXRef-item963247
FileChecksum: SHA1: 027e8dfe742b4d3f5247b055a360ee356e7e4ee6
FileChecksum: SHA256: f1b09093cb3bbc138ccc10669c1d6c0c890e01b0bc5ed59164d3f464bb4b48fa
FileChecksum: MD5: 945bf576468e850f91738a41eab455df
LicenseConcluded: Apache-2.0

LicenseInfoInFile: Apache-2.0
FileCopyrightText: <text> Copyright 2024-2025 Sony Group Corporation SPDX-License-Identifier: Apache-2.0 NOTICE: THE LICENSE STATEMENT ABOVE IS JUST FOR DEMONSTRATION. </text>



##-------------------------
## License Information
##-------------------------

''')

    # Generate binaries
    binary_with_metadata = test_dir / 'binary_with_metadata'
    binary_with_metadata_no_license = test_dir / 'binary_with_metadata_no_license'
    multi_source_binary_with_metadata = (test_dir / 'multi_source_binary_'
                                         'with_metadata')
    binary_without_plugin = test_dir / 'binary_without_plugin'

    compile_with_plugin(get_esstra_so_link_paths, str(simple_c),
                        str(binary_with_metadata), fail_on_error=True)
    compile_with_plugin(get_esstra_so_link_paths, str(nolicense_c),
                        str(binary_with_metadata_no_license), fail_on_error=True)
    multiple_source_files = f'{str(main_c)} {str(helper_c)}'
    compile_with_plugin(get_esstra_so_link_paths, multiple_source_files,
                        str(multi_source_binary_with_metadata),
                        fail_on_error=True)
    compile_without_plugin(str(simple_c), str(binary_without_plugin),
                           fail_on_error=False)

    # Yield to allow tests to run
    yield

    # Clean up the above created test directory after tests
    shutil.rmtree(test_dir)


@pytest.fixture
def setup_test_files(generate_test_files):
    '''Test fixture to create test binary files'''
    # Create test binary files with metadata
    test_dir = Path(TEST_DIR)
    binary_with_metadata = test_dir / 'binary_with_metadata'
    binary_with_metadata_no_license = test_dir / 'binary_with_metadata_no_license'
    binary_without_plugin = test_dir / 'binary_without_plugin'
    multi_source_binary_with_metadata = (test_dir / 'multi_source_binary_'
                                         'with_metadata')
    info_file = (test_dir / 'simple.spdx')
    info_file2 = (test_dir / 'main.spdx')
    info_file3 = (test_dir / 'helper.spdx')
    info_file4 = (test_dir / 'nolicense.spdx')

    # Ensure test files exist
    assert binary_with_metadata.exists(), 'Test binary with metadata not found'
    assert binary_without_plugin.exists(), ('Test binary without'
                                            ' metadata not found')
    assert multi_source_binary_with_metadata.exists(), ('Test binary with'
                                                        ' multiple sources not'
                                                        ' found')
    assert info_file.exists(), ('Test spdx not found')

    return {
        'with_metadata': str(binary_with_metadata),
        'metadata_with_nolicense': str(binary_with_metadata_no_license),
        'without_plugin': str(binary_without_plugin),
        'with_multiple_metadata': (f'{str(binary_with_metadata)} '
                                   f'{str(multi_source_binary_with_metadata)}'
                                   ),
        'multi_source_binary_with_metadata': str(
            multi_source_binary_with_metadata),
        'info_file': str(info_file),
        'info_file2': str(info_file2),
        'info_file3': str(info_file3),
        'info_file4': str(info_file4)

    }
