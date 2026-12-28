# Loaded by the flight software's own CMake build through CMAKE_PROJECT_INCLUDE. Once all its
# targets exist, swaps the simulator in adcs_sim for ours. Nothing in its folder is changed.
if(NOT CUBESAT_ADCS_ATTACHED)
  set(CUBESAT_ADCS_ATTACHED ON)
  set(CUBESAT_ADCS_C "${CMAKE_CURRENT_LIST_DIR}")
  function(cubesat_adcs_attach)
    get_target_property(files adcs_sim SOURCES)
    list(REMOVE_ITEM files src/simulation/adcs_simulator.c)
    list(APPEND files "${CUBESAT_ADCS_C}/simulator.c" "${CUBESAT_ADCS_C}/socket.c")
    set_property(TARGET adcs_sim PROPERTY SOURCES "${files}")
    target_include_directories(adcs_sim PRIVATE "${CUBESAT_ADCS_C}")
  endfunction()
  cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL cubesat_adcs_attach)
endif()
