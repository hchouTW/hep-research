# g4sim_digi: the digitization of scintillation bins in C++ (g4sim S8, Section 10.5). C++17 standard library only, no Geant4.
# -ffp-contract=off and no -ffast-math: it must agree with core/simulation/digitize.py bit for bit where the C library agrees with Python.
cmake_minimum_required(VERSION 3.16...3.27)
project(g4sim_digi CXX)
add_executable(g4sim_digi g4sim_digi.cc)
target_include_directories(g4sim_digi PRIVATE ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/../g4sim)
target_compile_features(g4sim_digi PRIVATE cxx_std_17)

# Build identity, printed by `g4sim_digi --source-sha256`. One line "<sha256>  <path>\n" per file of sources.txt (paths relative to
# adapters/geant4/assets/), sorted by path in byte order, concatenated with no separator; the source hash is the lowercase hex SHA-256 of
# that text, as the Python side computes it. file(SHA256) runs at configure time, so every listed file and sources.txt itself are configure
# dependencies: a rebuild after an edit re-runs the configure step and embeds the new hash.
get_filename_component(G4SIM_DIGI_ASSETS "${CMAKE_CURRENT_SOURCE_DIR}/.." ABSOLUTE)
file(STRINGS "${CMAKE_CURRENT_SOURCE_DIR}/sources.txt" G4SIM_DIGI_SOURCES REGEX "^[^#]")
list(SORT G4SIM_DIGI_SOURCES)
set(G4SIM_DIGI_SOURCE_LINES "")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/sources.txt")
foreach(G4SIM_DIGI_SOURCE IN LISTS G4SIM_DIGI_SOURCES)
  file(SHA256 "${G4SIM_DIGI_ASSETS}/${G4SIM_DIGI_SOURCE}" G4SIM_DIGI_FILE_SHA256)
  string(APPEND G4SIM_DIGI_SOURCE_LINES "${G4SIM_DIGI_FILE_SHA256}  ${G4SIM_DIGI_SOURCE}\n")
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${G4SIM_DIGI_ASSETS}/${G4SIM_DIGI_SOURCE}")
endforeach()
string(SHA256 G4SIM_DIGI_SOURCE_SHA256 "${G4SIM_DIGI_SOURCE_LINES}")
target_compile_definitions(g4sim_digi PRIVATE "G4SIM_DIGI_SOURCE_SHA256=\"${G4SIM_DIGI_SOURCE_SHA256}\"")

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
  # GCC and Clang define no macro for -ffp-contract, so the setting is declared with -D next to the flag. Other compilers keep the
  # default G4SIM_DIGI_FP_CONTRACT, "unknown", so their binaries never pass the adapter's self-check. The identity guarantee rests on the
  # equivalence grid, not on this declaration.
  target_compile_options(g4sim_digi PRIVATE -ffp-contract=off)
  target_compile_definitions(g4sim_digi PRIVATE G4SIM_DIGI_FP_CONTRACT=off)
endif()
