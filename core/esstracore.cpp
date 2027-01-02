// SPDX-FileCopyrightText: Copyright 2024-2025 Sony Group Corporation
// SPDX-License-Identifier: GPL-3.0-or-later

#include <stdio.h>
#include <limits.h>
#include <errno.h>
#include <unistd.h>
#include <libgen.h>

#include <string>
#include <vector>
#include <map>
#include <set>
#include <algorithm>
#include <iostream>
#include <iomanip>
#include <filesystem>

#include "gcc-plugin.h"
#include "output.h"
#include "plugin-version.h"
#include "opts.h"

#include "WjCryptLib_Md5.h"
#include "WjCryptLib_Sha1.h"
#include "WjCryptLib_Sha256.h"


using std::vector;
using std::tuple;
using std::string;
using std::map;
using std::set;
using std::stringstream;

int plugin_is_GPL_compatible;


// version numbers
static const string tool_name = "ESSTRA Core";
static const string tool_version = "0.6.1";
static const string data_format_version = "0.2.0";

// section name
static const string section_name = ".esstra";

// metadata
static vector<string> allpaths;
using FileInfo = map<string, string>;
static map<string, FileInfo> infomap;

// hash algorithms
static const vector<string> supported_algos = {
    "md5",
    "sha256",
};
static vector<string> specified_algos;

// path substitution
static const string subst_map_delimiter = ":";
static vector<tuple<string, string>> subst_rule;
static const char file_prefix_map_separator = ' ';

// yaml
static const string yaml_item = "- ";
static const string yaml_indent = "  ";
static const string yaml_separator = "---";

// keys
static const string key_headers = "Headers";
static const string key_tool_name = "ToolName";
static const string key_tool_version = "ToolVersion";
static const string key_data_format_version = "DataFormatVersion";
static const string key_input_filename = "InputFileName";
static const string key_source_files = "SourceFiles";
static const string key_directory = "Directory";
static const string key_files = "Files";
static const string key_file = "File";
static const string key_md5 = "MD5";
static const string key_sha1 = "SHA1";
static const string key_sha256 = "SHA256";

// flags
enum MessageLevel {
    L_DEBUG  = 1U,
    L_INFO   = 1U << 2,
    L_NOTICE = 1U << 3,
    L_ERROR  = 1U << 4,
};
static uint8_t messages_to_show = L_ERROR | L_NOTICE;


// Some OSes (e.g. Hurd) explicitly need to specify PATH_MAX
// "4096" is specified in Linux, see /usr/include/linux/limits.h
#ifndef PATH_MAX
#define PATH_MAX 4096
#endif


/*
 * message
 */
static void
message(MessageLevel level, const char* format, ...) {
    if ((messages_to_show & level) == 0) return;
    va_list args;
    va_start(args, format);
    fprintf(stderr, "[%s] ", tool_name.c_str());
    vfprintf(stderr, format, args);
    fputs("\n", stderr);
    va_end(args);
}

/*
 * convert byte data to hex string
 */
static const string
bytes_to_string(uint8_t* bytes, unsigned size) {
    stringstream hexstream;
    hexstream << std::hex << std::setfill('0');
    while (size--) {
        hexstream << std::setw(2) << static_cast<int>(*bytes++);
    }
    return hexstream.str();
}

/*
 * check if specified algorithm is supported
 */
static bool
is_algo_supported(const string& algo) {
    return std::find(supported_algos.begin(), supported_algos.end(), algo) != supported_algos.end();
}

/*
 * calculate md5sum
 */
static const string
calc_md5(uint8_t *buffer, uint32_t size) {
    MD5_HASH hash;
    Md5Calculate(buffer, size, &hash);
    return bytes_to_string(hash.bytes, MD5_HASH_SIZE);
}

/*
 * calculate sha1sum
 */
static const string
calc_sha1(uint8_t *buffer, uint32_t size) {
    SHA1_HASH hash;
    Sha1Calculate(buffer, size, &hash);
    return bytes_to_string(hash.bytes, SHA1_HASH_SIZE);
}

/*
 * calculate sha256sum
 */
static const string
calc_sha256(uint8_t *buffer, uint32_t size) {
    SHA256_HASH hash;
    Sha256Calculate(buffer, size, &hash);
    return bytes_to_string(hash.bytes, SHA256_HASH_SIZE);
}

/*
 * remove trailing slahses
 */
static inline void
remove_traliing_slashes(string& path) {
    while (!path.empty() && path.back() == '/') {
        path.pop_back();
    }
}

/*
 * substitute path with subst_rule
 */
static string
substitute_path_prefix(const string& path)
{
    for (const auto& [subst_from, subst_to] : subst_rule) {
        message(L_DEBUG, "subst: '%s' => '%s'", subst_from.c_str(), subst_to.c_str());
        if (path.size() >= subst_from.size() &&
            path.compare(0, subst_from.size(), subst_from) == 0 &&
            // match whole directory names only: "/a/b" is not a prefix of "/a/bc"
            (path.size() == subst_from.size() || path[subst_from.size()] == '/' ||
             (!subst_from.empty() && subst_from.back() == '/'))) {
            string subst_rest(path.substr(subst_from.size()));
            if (subst_rest[0] == '/') {
                message(L_DEBUG, "eliminate heading '/' from '%s'", subst_rest.c_str());
                subst_rest = subst_rest.substr(1);
            }
            std::filesystem::path path_to(subst_to);
            std::filesystem::path path_rest(subst_rest);
            return (subst_to / path_rest).string();
        }
    }
    return path;
}

/*
 * PLUGIN_INCLUDE_FILE handler - collect paths of source files
 */
static void
collect_paths(void* gcc_data, void* /* user_data */) {
    string path(reinterpret_cast<const char*>(gcc_data));

    if (path[0] == '<') {
        message(L_INFO, "skip pseudo file: '%s'", path.c_str());
        return;
    }

    // get absolute path

    char resolved[PATH_MAX];
    if (!realpath(path.c_str(), resolved)) {
        perror((path + ": realpath() failed").c_str());
        return;
    }

    string resolved_path(resolved);
    if (find(allpaths.begin(), allpaths.end(), resolved_path) != allpaths.end()) {
        message(L_DEBUG, "skip registered path: '%s'", resolved_path.c_str());
        return;
    }

    allpaths.push_back(resolved_path);

    message(L_INFO, "path added '%s'", resolved_path.c_str());

    // calc checksum

    int fd = open(resolved, O_RDONLY);
    if (fd == 0) {
        perror("open() failed");
        return;
    }

    struct stat filestat;
    if (fstat(fd, &filestat) < 0) {
        perror((path + ": fstat() failed").c_str());
        return;
    }
    ssize_t st_size = (ssize_t)filestat.st_size;

    uint8_t* buffer = new uint8_t[st_size];
    ssize_t size = read(fd, buffer, st_size);
    close(fd);

    if (size != st_size) {
        fprintf(stderr, "size mismatch: st_size:%lu, read():%zd\n", st_size, size);
    } else {
        FileInfo finfo;
        // calculate hashes with specified algorithms
        finfo[key_sha1] = "'" + calc_sha1(buffer, size) + "'";

        // just for demonstration
        for (const auto &algo: specified_algos) {
            message(L_DEBUG, "calculate '%s' hash", algo.c_str());
            if (algo == "md5") {
                finfo[key_md5] = "'" + calc_md5(buffer, size) + "'";
            } else if (algo == "sha256") {
                finfo[key_sha256] = "'" + calc_sha256(buffer, size) + "'";
            } else {
                fprintf(stderr, "unsupported hash algorithm '%s'\n", algo.c_str());
            }
        }
        infomap[resolved] = finfo;
    }

    delete[] buffer;
}

/*
 * PLUGIN_FINISH_UNIT handler - create a new ELF section and store path data in it
 */
static void
create_section(void* /* gcc_data */, void* /* user_data */) {
    vector<string> strings_to_embed;

    // construct metadata in yaml format
    strings_to_embed.push_back(yaml_separator);

    // headers
    strings_to_embed.push_back(key_headers + ":");
    strings_to_embed.push_back(yaml_indent + key_tool_name + ": " + tool_name);
    strings_to_embed.push_back(yaml_indent + key_tool_version + ": " + tool_version);
    strings_to_embed.push_back(yaml_indent + key_data_format_version + ": " + data_format_version);
    strings_to_embed.push_back(yaml_indent + key_input_filename + ": " + main_input_filename);

    // source files
    if (allpaths.size() == 0) {
        strings_to_embed.push_back(key_source_files + ": {}");
    } else {
        strings_to_embed.push_back(key_source_files + ":");

        // sort directories using std::set
        set<string> sorted_dirs;
        map<string, vector<string>> dir_to_files;
        for (const auto& path : allpaths) {
            string directory = dirname(const_cast<char*>(string(path).c_str()));
            string filename = basename(const_cast<char*>(string(path).c_str()));
            sorted_dirs.insert(directory);
            dir_to_files[directory].push_back(filename);
        }

        // enumerate all directories and files
        for (const auto& directory : sorted_dirs) {
            // ---
            string substituted = substitute_path_prefix(directory);
            message(L_DEBUG, "directory: '%s' => '%s'", directory.c_str(), substituted.c_str());
            // ---
            strings_to_embed.push_back(yaml_item + key_directory + ": " + substituted);
            strings_to_embed.push_back(yaml_indent + key_files + ":");
            for (const auto& filename : dir_to_files[directory]) {
                message(L_DEBUG, "dir: %s", directory.c_str());
                strings_to_embed.push_back(yaml_indent + yaml_item + key_file + ": " + filename);
                string path = directory + "/" + filename;
                for (const auto& elem : infomap[path]) {
                    strings_to_embed.push_back(
                        yaml_indent + yaml_indent + elem.first + ": " + elem.second);
                }
            }
        }
    }

    // calculate size of metadata
    int datasize = 0;
    for (const auto& item : strings_to_embed) {
        datasize += item.size() + 1;  // plus 1 for null-character temination
    }
    message(L_DEBUG, "size=%d", datasize);

    // add assembly code
    fprintf(asm_out_file, "\t.pushsection %s\n", section_name.c_str());
    for (const auto& item : strings_to_embed) {
        fprintf(asm_out_file, "\t.ascii \"%s\\n\"\n", item.c_str());
    }
    fprintf(asm_out_file, "\t.popsection\n");

    message(L_INFO, "added metadata to assembly output of '%s'", in_fnames[0]);
}

/*
 * split connected argument
 */
static void
split_connected_args(const char* arg, char separator, vector<string>& parsed_args) {
    string elem;
    while (*arg) {
        if (*arg == separator) {
            if (elem.length() > 0) {
                message(L_DEBUG, "parsed: %s", elem.c_str());
                parsed_args.push_back(elem);
            }
            elem = "";
        } else {
            elem += string(arg, 1);
        }
        arg++;
    }
    if (elem.length() > 0) {
        message(L_DEBUG, "parsed: %s", elem.c_str());
        parsed_args.push_back(elem);
    }
}

/*
 * parse value of file-prefix-map option
 */
static bool
parse_file_prefix_map_option(const char* arg) {
    vector<string> args;
    split_connected_args(arg, file_prefix_map_separator, args);

    int errors = 0;
    for (const auto& elem : args) {
        size_t delimiter_pos = elem.find(subst_map_delimiter);
        message(L_DEBUG, "subst_rule: %s, pos:%u, npos:%u",
                elem.c_str(), delimiter_pos, string::npos);
        if (delimiter_pos == string::npos) {
            message(L_ERROR, "argument '%s' must contain '%s'", elem.c_str(),
                    subst_map_delimiter.c_str());
            errors++;
            continue;
        }
        if (delimiter_pos == 0 || delimiter_pos == elem.size() - 1) {
            message(L_ERROR,
                    "both sides of '%s' must be strings in argument '%s'",
                    elem.c_str(), subst_map_delimiter.c_str());
            errors++;
            continue;
        }
        message(L_DEBUG, "delimiter_pos = %d", delimiter_pos);
        string subst_from(elem.substr(0, delimiter_pos));
        string subst_to(elem.substr(delimiter_pos + 1));
        message(L_DEBUG, "rule (string): '%s' => '%s'", subst_from.c_str(), subst_to.c_str());
        remove_traliing_slashes(subst_from);
        remove_traliing_slashes(subst_to);
        message(L_DEBUG, "rule (after removing slashes): '%s' => '%s'", subst_from.c_str(), subst_to.c_str());
        if (subst_from.find(subst_map_delimiter) != string::npos ||
            subst_to.find(subst_map_delimiter) != string::npos) {
            message(L_ERROR,
                    "argument '%s' must contain only a single '%s'",
                    elem.c_str(), subst_map_delimiter.c_str());
            errors++;
            continue;
        }
        std::filesystem::path path_from(subst_from);
        std::filesystem::path path_to(subst_to);
        const tuple<string, string> subst_map = {
            path_from.string(),
            path_to.string(),
        };
        subst_rule.push_back(subst_map);
        message(L_DEBUG, "rule (tuple of path): '%s' => '%s'",
                std::get<0>(subst_map).c_str(),
                std::get<1>(subst_map).c_str());

    }
    return errors == 0;
}

/*
 * check that this plugin reads the running GCC correctly
 *
 * The plugin depends on two things which are fixed when it is built: the numbers
 * of the plugin events and the position of main_input_filename in global_options.
 * Check them directly instead of comparing versions, because a package update of
 * GCC changes its version strings without changing either of them.
 * main_input_basename sits next to main_input_filename and has the same value
 * for a file name without a directory, so check both to detect a shift by one.
 */
static bool
is_compatible_gcc() {
    if (get_named_event_id("PLUGIN_INCLUDE_FILE", NO_INSERT) != PLUGIN_INCLUDE_FILE ||
        get_named_event_id("PLUGIN_FINISH_UNIT", NO_INSERT) != PLUGIN_FINISH_UNIT) {
        return false;
    }
    if (num_in_fnames == 0) {
        // cc1 reads the standard input
        return main_input_filename == nullptr && main_input_basename == nullptr;
    }
    if (main_input_filename != in_fnames[0]) {
        return false;
    }
    const char* slash = strrchr(in_fnames[0], '/');
    return main_input_basename == (slash ? slash + 1 : in_fnames[0]);
}

/*
 * describe GCC with its version, date, and target
 */
static string
describe_gcc(const struct plugin_gcc_version* version) {
    const string args(version->configuration_arguments);
    const string key("--target=");
    const size_t pos = args.find(key);
    string target;
    if (pos != string::npos) {
        const size_t from = pos + key.size();
        target = " (" + args.substr(from, args.find(' ', from) - from) + ")";
    }
    return string(version->basever) + " " + version->datestamp + target;
}

/*
 * initialization
 */
int
plugin_init(struct plugin_name_args* plugin_info,
            struct plugin_gcc_version* version) {
    if (!is_compatible_gcc()) {
        message(L_ERROR, "initialization failed: version mismatch: built for GCC %s, running on GCC %s",
                describe_gcc(&gcc_version).c_str(), describe_gcc(version).c_str());
        message(L_ERROR, "see \"After Updating GCC\" in README.md of ESSTRA");
        return 1;
    }

    bool error = false;

    const struct plugin_argument *argv = plugin_info->argv;
    int argc = plugin_info->argc;

    while (argc--) {
        if (strcmp(argv->key, "debug") == 0) {
            if (argv->value == NULL || atoi(argv->value) != 0) {
                messages_to_show |= L_DEBUG | L_ERROR | L_NOTICE | L_INFO;
                message(L_DEBUG, "debug mode enabled");
            }
        } else if (strcmp(argv->key, "file-prefix-map") == 0) {
            message(L_DEBUG, "file-prefix-map: %s", argv->value);
            if (!parse_file_prefix_map_option(argv->value)) {
                error = true;
                message(L_ERROR, "parse error: file-refix-map");
            }
        } else if (strcmp(argv->key, "checksum") == 0) {
            message(L_DEBUG, "arg-checksum: %s", argv->value);
            specified_algos.clear(); // delete default algo
            split_connected_args(argv->value, ',', specified_algos);
            // check if specified algos are supported
            for (const auto& algo: specified_algos) {
                if (!is_algo_supported(algo)) {
                    message(L_ERROR, "algorithm '%s' not supported\n", algo.c_str());
                    error = true;
                }
                message(L_DEBUG, "algo: '%s'", algo.c_str());
            }
        } else if (strcmp(argv->key, "verbose") == 0) {
            messages_to_show |= L_ERROR | L_NOTICE | L_INFO;
            message(L_DEBUG, "verbose mode enabled");
        } else if (strcmp(argv->key, "silent") == 0) {
            messages_to_show &= ~(L_ERROR | L_INFO | L_DEBUG);
            message(L_DEBUG, "silent mode enabled");
        } else if (strcmp(argv->key, "show-error") == 0) {
            messages_to_show |= L_ERROR;
            message(L_DEBUG, "show errors");
        } else {
            message(L_ERROR, "unknown option: %s", argv->key);
            error = true;
        }
        argv++;
    }

    message(L_INFO, "main_input_filename: %s", main_input_filename);

    if (error) {
        message(L_ERROR, "error occurred.");
        return 1;
    }

    register_callback(plugin_info->base_name,
                      PLUGIN_INCLUDE_FILE, collect_paths, 0);

    register_callback(plugin_info->base_name,
                      PLUGIN_FINISH_UNIT, create_section, 0);

    return 0;
}
