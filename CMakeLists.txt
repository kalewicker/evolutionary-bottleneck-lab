cmake_minimum_required(VERSION 3.24)
project(ebl VERSION 0.1.0 LANGUAGES CXX)

set(CMAKE_CXX_EXTENSIONS OFF)
option(EBL_SANITIZERS "Enable AddressSanitizer and UndefinedBehaviorSanitizer" OFF)
if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    add_compile_options(-Wall -Wextra -Wpedantic -Wconversion -Wsign-conversion)
    if(EBL_SANITIZERS)
        add_compile_options(-fsanitize=address,undefined -fno-omit-frame-pointer)
        add_link_options(-fsanitize=address,undefined)
    endif()
elseif(EBL_SANITIZERS)
    message(FATAL_ERROR "EBL_SANITIZERS requires Clang or GCC")
endif()

add_library(ebl_core src/config.cpp src/world.cpp src/founder.cpp src/checkpoint.cpp src/accessibility.cpp src/b05.cpp)
target_include_directories(ebl_core PUBLIC include)
target_compile_features(ebl_core PUBLIC cxx_std_20)

add_executable(ebl app/main.cpp app/replay.cpp app/b01.cpp app/b05.cpp)
target_link_libraries(ebl PRIVATE ebl_core)

include(CTest)
if(BUILD_TESTING)
    add_executable(ebl_tests tests/world_tests.cpp)
    target_link_libraries(ebl_tests PRIVATE ebl_core)
    add_test(NAME ebl_core_contracts COMMAND ebl_tests)
    add_executable(ebl_b05_fixture tests/b05_fixture.cpp)
    target_link_libraries(ebl_b05_fixture PRIVATE ebl_core)
    add_test(NAME b05_processing_controls COMMAND ebl_b05_fixture)
    add_executable(ebl_b05_bypass tests/b05_bypass.cpp)
    target_link_libraries(ebl_b05_bypass PRIVATE ebl_core)
    add_executable(ebl_b05_mutation tests/b05_mutation.cpp)
    target_link_libraries(ebl_b05_mutation PRIVATE ebl_core)
    add_test(NAME validate_fixture COMMAND ebl validate --config "${CMAKE_CURRENT_SOURCE_DIR}/configs/fixtures/replication.toml")
    add_test(NAME reject_duplicate_key COMMAND ebl validate --config "${CMAKE_CURRENT_SOURCE_DIR}/configs/fixtures/invalid.toml")
    set_tests_properties(reject_duplicate_key PROPERTIES WILL_FAIL TRUE)
    add_test(NAME run_replication_fixture COMMAND ebl fixture --config "${CMAKE_CURRENT_SOURCE_DIR}/configs/fixtures/replication.toml")
    find_package(Python3 3.10 QUIET COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
        add_test(NAME checkpoint_cli_replay COMMAND "${Python3_EXECUTABLE}"
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_replay.py" --binary $<TARGET_FILE:ebl>)
        add_test(NAME segment_crash_recovery COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_segment_recovery.py" --binary $<TARGET_FILE:ebl>)
        add_test(NAME branch_ancestry COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_branch_ancestry.py" --binary $<TARGET_FILE:ebl>)
        add_test(NAME b01_accessibility COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_b01_accessibility.py" --binary $<TARGET_FILE:ebl>)
        add_test(NAME b01_population COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_b01_population.py" --binary $<TARGET_FILE:ebl>)
        add_test(NAME e03_eligibility COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_e03_eligibility.py")
        add_test(NAME b01_treatments COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_b01_treatments.py" --binary $<TARGET_FILE:ebl>)
        add_test(NAME b01_endpoint_handoff COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_b01_endpoints.py" --binary $<TARGET_FILE:ebl>)
        add_test(NAME e04_fork_report COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_e04_b01.py" --binary $<TARGET_FILE:ebl>)
        add_test(NAME b05_processing_replay COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_b05_processing.py"
            --binary $<TARGET_FILE:ebl> --fixture $<TARGET_FILE:ebl_b05_fixture>)
        add_test(NAME b05_food_transition COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/calibrate_b05.py"
            --binary $<TARGET_FILE:ebl> --transition-only)
        add_test(NAME b05_bypass_cost COMMAND "${Python3_EXECUTABLE}" -B
            "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_b05_bypass.py"
            --fixture $<TARGET_FILE:ebl_b05_bypass> --require-gate)
    endif()
endif()
