# Loaded by the flight software's own CMake build through CMAKE_PROJECT_INCLUDE. Once all its
# targets exist, swaps the simulator in adcs_sim for ours. Nothing in its folder is changed.
if(NOT SATGYM_ATTACHED)
  set(SATGYM_ATTACHED ON)
  set(SATGYM_C "${CMAKE_CURRENT_LIST_DIR}")
  function(satgym_attach)
    get_target_property(files adcs_sim SOURCES)
    list(REMOVE_ITEM files src/simulation/adcs_simulator.c)
    list(APPEND files "${SATGYM_C}/simulator.c" "${SATGYM_C}/socket.c")
    set_property(TARGET adcs_sim PROPERTY SOURCES "${files}")
    target_include_directories(adcs_sim PRIVATE "${SATGYM_C}")
  endfunction()
  cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL satgym_attach)
endif()
