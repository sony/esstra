# SPDX-FileCopyrightText: Copyright 2024-2025 Sony Group Corporation
# SPDX-License-Identifier: MIT

CXX := g++
PLUGIN_INCLUDE_DIR := $(shell $(CXX) -print-file-name=plugin)
CXXFLAGS += -Wall -Wextra -I$(PLUGIN_INCLUDE_DIR)/include -fPIC -fno-rtti -O2 -std=c++17

ESSTRACORE_SRC := esstracore.cpp
ESSTRACORE := esstracore.so

# hash functions
THIRD_PARTY_DIR = ../third-party
WJCRYPTLIB_DIR := $(THIRD_PARTY_DIR)/WjCryptLib/lib
WJCRYPTLIB_FILES := \
	$(WJCRYPTLIB_DIR)/WjCryptLib_Md5.c \
	$(WJCRYPTLIB_DIR)/WjCryptLib_Sha1.c \
	$(WJCRYPTLIB_DIR)/WjCryptLib_Sha256.c
ESSTRACORE_SRC += $(WJCRYPTLIB_FILES)
CXXFLAGS += -I $(WJCRYPTLIB_DIR)

.PHONY: all clean compiler-changed

all: $(ESSTRACORE)

# rebuild the plugin when the compiler is not the one it was built with
BUILT_WITH := .built-with
GCC_ID := $(shell LC_ALL=C $(CXX) -v 2>&1 | grep -E '^(Target|Configured with|gcc version)' | cksum)
ifneq ($(GCC_ID),$(shell cat $(BUILT_WITH) 2>/dev/null))
$(ESSTRACORE): compiler-changed
endif

$(WJCRYPTLIB_FILES):
	(cd $(THIRD_PARTY_DIR) && git submodule init && git submodule update)

$(ESSTRACORE): $(ESSTRACORE_SRC)
	$(CXX) -shared $(CXXFLAGS) $(CPPFLAGS) $(LDFLAGS) $(ESSTRACORE_SRC) -o $@
	@rm -f $(BUILT_WITH) && echo "$(GCC_ID)" > $(BUILT_WITH)

clean:
	rm -f *.so $(BUILT_WITH)
