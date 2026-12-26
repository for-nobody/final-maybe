add_executable(fm_toolchain_test main.cpp probe.c probe.h)

if(MSVC)
  target_compile_options(fm_toolchain_test PRIVATE /W4 /utf-8
    $<$<COMPILE_LANGUAGE:CXX>:/permissive->
    $<$<COMPILE_LANGUAGE:CXX>:/Zc:__cplusplus>)
else()
  target_compile_options(fm_toolchain_test PRIVATE -Wall -Wextra -Wpedantic)
endif()

add_test(NAME toolchain.c17_cpp20 COMMAND fm_toolchain_test)
