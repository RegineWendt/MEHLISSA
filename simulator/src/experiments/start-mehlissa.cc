/*
 * Copyright (c) 2025 Universität zu Lübeck [WENDT] and Technische Universität
 * Berlin [DEBUS] This program is free software; you can redistribute it and/or
 * modify it under the terms of the GNU General Public License version 2 as
 * published by the Free Software Foundation;
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program; if not, write to the Free Software
 * Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307 USA
 *
 * Author: Regine Wendt <regine.wendt@uni-luebeck.de>
 * Author: Lisa Y. Debus <debus@ccs-labs.org>
 */

#include "../bloodcircuit/BloodCircuit.h"
#include "../bloodcircuit/FingerprintLog.h"
#include "Simulator.h"
#include <fstream>
#include <iostream>
#include <sstream>
// #include "../libs/boost_1_82_0/boost/program_options.hpp"
#include <boost/program_options.hpp>

using namespace std;
using namespace experiments;
namespace po = boost::program_options;

int main(int argc, char *argv[]) {
    try {
        clock_t start, finish;

        int numOfParticles;
        int simulationDuration;
        int injectionVessel;
        int numOfCollectors;
        int numOfLocators;
        // Particle Mode - Set mode to one if you want to simulate ldl
        // particles, and to two if you want so simulate liquid biopsy. See
        // BloodCircuit.cc Line 197ff for the setup of both scenarios
        int particleMode;
        bool isDeterministic;
        string networkFile;
        string transitionsFile;
        string fingerprintFile;
        double simStep;
        int parallel;
        unsigned int seed;
        bool legacySkip;
        bool legacyStreams;
        bool legacyFingerprintCheck;
        string diameterFile;
        string simFile;
        string gwFile;
        string configFile;
        string flowLogPrefix;
        string flowLogEvents;
        string fingerprintLogFile;
        string fingerprintReadout;
        int leftHeart;
        int rightHeart;
        string heartVessels;
        double heartTransitTime;
        double kind2TransitTime;
        string transitTimeFile;

        // Defaults: BP3D model with ICRP 89 flows and times, as in
        // configs/transport_bp3d_icrp_vk.cfg (tests/model/check_defaults.sh
        // checks that both agree). Paths are relative to simulator/run.
        // The old 95-vessel model: --config ../configs/transport_old95*.cfg
        po::options_description desc("Allowed options");
        desc.add_options()
            //("help", "produce help message") // TODO: add help message
            ("simulationStep", po::value<double>(&simStep)->default_value(1),
             "simulationStep")(
                "simulationDuration",
                po::value<int>(&simulationDuration)->default_value(10),
                "simulationDuration")(
                "numOfParticles",
                po::value<int>(&numOfParticles)->default_value(10),
                "numOfParticles")(
                "numOfCollectors",
                po::value<int>(&numOfCollectors)->default_value(0),
                "numOfCollectors")(
                "numOfLocators",
                po::value<int>(&numOfLocators)->default_value(0),
                "numOfLocators")(
                "particleMode", po::value<int>(&particleMode)->default_value(0),
                "particleMode")(
                "injectionVessel",
                po::value<int>(&injectionVessel)->default_value(2426),
                "injectionVessel (default: BP3D aorta ascendens)")(
                "isDeterministic",
                po::value<bool>(&isDeterministic)->default_value(true),
                "isDeterministic")(
                "legacyStreams",
                po::value<bool>(&legacyStreams)->default_value(false),
                "keep the stream when leaving a Kind-2 segment (BVS) instead "
                "of a random stream")(
                "diameterFile",
                po::value<string>(&diameterFile)
                    ->default_value("../../models/bp3d/vessels_closed_diameters.csv"),
                "CSV id,diameter_cm: stream offsets scaled to the vessel "
                "diameter (empty: fixed 0.25 cm grid as in BVS)")(
                "legacySkip",
                po::value<bool>(&legacySkip)->default_value(false),
                "reproduce the original bug: after a vessel transfer the "
                "next particle of the stream is not moved in that time step "
                "(only for reproducing results of earlier MEHLISSA 2.0 "
                "versions)")(
                "seed",
                po::value<unsigned int>(&seed)->default_value(5489),
                "random seed for deterministic runs (5489 = previous "
                "behaviour)")("parallel",
                                   po::value<int>(&parallel)->default_value(1),
                                   "parallel")(
                "simFile",
                po::value<string>(&simFile)->default_value("csvNano.csv"),
                "simFile")(
                "gwFile",
                po::value<string>(&gwFile)->default_value("gwDetect.csv"),
                "gwFile")("networkFile",
                          po::value<string>(&networkFile)
                              ->default_value("../../models/bp3d/vessels_closed.csv"),
                          "networkFile")(
                "transitionsFile",
                po::value<string>(&transitionsFile)
                    ->default_value("../../models/bp3d/vessels_closed_transitions_icrp89_d3.csv"),
                "transitionsFile")(
                "fingerprintFile",
                po::value<string>(&fingerprintFile)
                    ->default_value("none"),
                "fingerprintFile")(
                "heartVessels",
                po::value<string>(&heartVessels)->default_value("4072,4073,4074,4075,4076,4077,4078,4079,4080"),
                "comma-separated IDs of heart vessels")(
                "heartTransitTime",
                po::value<double>(&heartTransitTime)->default_value(1.005),
                "time to cross one heart vessel in s")(
                "transitTimeFile",
                po::value<string>(&transitTimeFile)
                    ->default_value("../../models/bp3d/vessels_closed_times_icrp89_d3_threshold.csv"),
                "CSV with per-vessel transit times (columns id, "
                "transit_time_s), e.g. from model-generation/hemodynamics/icrp_times.py")(
                "kind2TransitTime",
                po::value<double>(&kind2TransitTime)->default_value(4.0),
                "time to cross a Kind-2 segment (organ/capillary) in s")(
                "flowLog",
                po::value<string>(&flowLogPrefix)->default_value(""),
                "prefix for plausibility logs (<prefix>_halfcircuits.csv, "
                "<prefix>_entries.csv); empty = off")(
                "flowLogEvents",
                po::value<string>(&flowLogEvents)->default_value(""),
                "comma-separated vessel IDs: every entry into them is "
                "written to <prefix>_events.csv (needs flowLog)")(
                "leftHeart", po::value<int>(&leftHeart)->default_value(4080),
                "left heart pump vessel (end of the pulmonary circuit)")(
                "rightHeart", po::value<int>(&rightHeart)->default_value(4075),
                "right heart pump vessel (end of the systemic circuit)")(
                "legacyFingerprintCheck",
                po::value<bool>(&legacyFingerprintCheck)->default_value(false),
                "fingerprinting only in the vessel a nanodevice is in at a step "
                "boundary, not in vessels passed within a step (earlier "
                "MEHLISSA 2.0)")(
                "fingerprintLog",
                po::value<string>(&fingerprintLogFile)->default_value(""),
                "CSV event log of the fingerprinting scenario (release, ready, "
                "collect, arrive); empty = off")(
                "fingerprintReadout",
                po::value<string>(&fingerprintReadout)->default_value(""),
                "comma-separated readout vessel IDs (e.g. wrist): first entry "
                "of each loaded Nanocollector is logged (needs "
                "fingerprintLog)")(
                "config",
                po::value<string>(&configFile)->default_value(""),
                "file with option=value lines; command line wins");
        po::variables_map vm;
        po::store(po::parse_command_line(argc, argv, desc), vm);
        // optional config file; values given on the command line win
        string cfg = vm["config"].as<string>();
        if (!cfg.empty()) {
            std::ifstream cfgStream{cfg};
            if (!cfgStream.good())
                throw runtime_error("cannot read config file " + cfg);
            po::store(po::parse_config_file(cfgStream, desc), vm);
        }
        po::notify(vm);

        vector<int> heartIDs;
        {
            std::stringstream ids(heartVessels);
            string id;
            while (std::getline(ids, id, ','))
                if (!id.empty())
                    heartIDs.push_back(std::stoi(id));
        }
        BloodCircuit::SetTransitTimes(kind2TransitTime, heartIDs,
                                      heartTransitTime);
        BloodCircuit::SetTransitTimeFile(transitTimeFile);
        BloodCircuit::SetOutputFiles(simFile, gwFile);
        if (!flowLogPrefix.empty())
            bloodcircuit::FlowTracker::Enable(
                flowLogPrefix + "_halfcircuits.csv",
                flowLogPrefix + "_entries.csv", leftHeart, rightHeart,
                heartIDs);
        if (!flowLogEvents.empty()) {
            if (flowLogPrefix.empty())
                throw runtime_error("flowLogEvents needs flowLog");
            vector<int> ids;
            std::stringstream ss(flowLogEvents);
            string id;
            while (std::getline(ss, id, ','))
                if (!id.empty())
                    ids.push_back(std::stoi(id));
            bloodcircuit::FlowTracker::EnableEvents(
                flowLogPrefix + "_events.csv", ids);
        }

        if (!fingerprintLogFile.empty()) {
            vector<int> ids;
            std::stringstream ss(fingerprintReadout);
            string id;
            while (std::getline(ss, id, ','))
                if (!id.empty())
                    ids.push_back(std::stoi(id));
            bloodcircuit::FingerprintLog::Enable(fingerprintLogFile, ids);
        }
        BloodVessel::legacySkipAfterTransfer = legacySkip;
        BloodVessel::legacyStreams = legacyStreams;
        BloodVessel::legacyFingerprintCheck = legacyFingerprintCheck;
        BloodCircuit::SetDiameterFile(diameterFile);
        BloodCircuit::SetRandomSeed(seed);
        BloodCircuit::SetVasculature(networkFile, transitionsFile,
                                     fingerprintFile);
        shared_ptr<BloodCircuit> circuit = BloodCircuit::BeginSimulation(
            simulationDuration, numOfParticles, injectionVessel,
            numOfCollectors, numOfLocators, particleMode, isDeterministic);

        Simulator simulator(parallel, simStep, circuit);
        start = clock();
        simulator.Simulate(simulationDuration);
        finish = clock();
        bloodcircuit::FlowTracker::Finish();
        bloodcircuit::FingerprintLog::Finish();
        cout << "Time total: " << simulationDuration << "s " << endl;
        cout << numOfParticles << " Particle, " << numOfLocators
             << " Nanolocators, " << numOfCollectors << " Nanocollectors, "
             << "  -> " << (finish - start) / 1000000
             << "s ------------------------" << endl;
        cout << "Injection Vessel: " << injectionVessel << endl;

    } catch (const exception &e) {
        cout << "Exception " << e.what() << endl;
        return 1;
    }
}
