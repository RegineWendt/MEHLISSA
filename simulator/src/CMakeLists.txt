cmake_minimum_required(VERSION 3.15...3.30)

project(
    MEHLISSA_2.0
    VERSION 1.0
    LANGUAGES CXX)

set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY "../lib")
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY "../lib")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "../bin")

find_package(Boost COMPONENTS program_options REQUIRED)
add_library(MehlissaLib 
    bloodcircuit/BloodCircuit.cc  bloodcircuit/BloodCircuit.h
    bloodcircuit/Bloodstream.cc  bloodcircuit/Bloodstream.h
    bloodcircuit/BloodVessel.cc  bloodcircuit/BloodVessel.h
    bloodcircuit/FlowTracker.cc  bloodcircuit/FlowTracker.h
    bloodcircuit/FingerprintLog.cc  bloodcircuit/FingerprintLog.h
    particles/CancerCell.cc  particles/CancerCell.h
    particles/CarTCell.cc  particles/CarTCell.h
    particles/TCell.cc  particles/TCell.h
    particles/Particle.cc  particles/Particle.h
    particles/Nanocollector.cc  particles/Nanocollector.h
    particles/Nanolocator.cc  particles/Nanolocator.h
    particles/Nanoparticle.cc  particles/Nanoparticle.h
    utils/GlobalTimer.cc  utils/GlobalTimer.h
    utils/IDCounter.cc  utils/IDCounter.h
    utils/Position.cc  utils/Position.h
    utils/Printer.cc  utils/Printer.h
    utils/Randomizer.cc  utils/Randomizer.h
    utils/RandomStream.cc  utils/RandomStream.h
    experiments/Simulator.cc  experiments/Simulator.h
)
add_executable(MehlissaCancer 
    experiments/start-cartcelltherapy.cc
)

add_executable(Mehlissa
    experiments/start-mehlissa.cc
)

include_directories(${Boost_INCLUDE_DIRS})
target_link_libraries(MehlissaCancer PRIVATE MehlissaLib 
                      ${Boost_LIBRARIES})

target_link_libraries(Mehlissa PRIVATE MehlissaLib
                      ${Boost_LIBRARIES})

set_property(TARGET MehlissaLib PROPERTY CXX_STANDARD 23)
set_property(TARGET MehlissaCancer PROPERTY CXX_STANDARD 23)
set_property(TARGET Mehlissa PROPERTY CXX_STANDARD 23)

# Regression test: old 95-vessel model against stored reference outputs.
enable_testing()
add_test(NAME regression_95_v2
         COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/../tests/regression/run_regression.sh
                 $<TARGET_FILE_DIR:Mehlissa> v2)

# Smoke test: BP3D model runs and all particles stay on their vessels.
add_test(NAME bp3d_model_positions
         COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/../tests/model/run_bp3d_check.sh
                 $<TARGET_FILE_DIR:Mehlissa>)

# Seeds: same seed reproduces, other seed or random seed differs.
add_test(NAME seeds
         COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/../tests/regression/check_seeds.sh
                 $<TARGET_FILE_DIR:Mehlissa>)

# Built-in defaults: same as configs/transport_bp3d_icrp_vk.cfg.
add_test(NAME defaults_bp3d
         COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/../tests/model/check_defaults.sh
                 $<TARGET_FILE_DIR:Mehlissa>)
