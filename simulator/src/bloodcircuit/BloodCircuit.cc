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

#include "BloodCircuit.h"
#include <fstream>
#include <sstream>

/**
 * This function sets the BloodVessel map of the human body of a female:
 * hight 1.72m, weight 69kg, age 29.
 */

namespace bloodcircuit {

string BloodCircuit::vasculatureFile;
string BloodCircuit::transitionsFile;
string BloodCircuit::fingerprintFile;
double BloodCircuit::kind2TransitTime = 4.0;
string BloodCircuit::transitTimeFile = "";
string BloodCircuit::diameterFile = "";
unsigned int BloodCircuit::randomSeed = mt19937::default_seed;
string BloodCircuit::simOutputFile = "csvNano.csv";
string BloodCircuit::gwOutputFile = "gwDetect.csv";
vector<int> BloodCircuit::heartVessels = {2, 58};
double BloodCircuit::heartTransitTime = 0.8;

BloodCircuit::BloodCircuit(shared_ptr<Printer> printer) {
    m_bloodvessels = map<int, shared_ptr<BloodVessel>>();
    this->printer = printer;
    ReadInBloodCircuit(vasculatureFile);
    ApplyTransitTimes();
    ApplyDiameters();
    ConnectBloodVessels();
    SetTransitionProbabilities();
    SetFingerprintTimes();
}

BloodCircuit::BloodCircuit(unsigned int numberOfCancerCells,
                           unsigned int numberOfCarTCells,
                           unsigned int numberOfTCells,
                           unsigned int injectionVessel,
                           unsigned int detectionVessel,
                           unsigned int injectionTime,
                           shared_ptr<Printer> printer) {
    m_bloodvessels = map<int, shared_ptr<BloodVessel>>();
    this->printer = printer;
    ReadInBloodCircuit(vasculatureFile);
    ApplyTransitTimes();
    ApplyDiameters();
    ConnectBloodVessels();
    SetTransitionProbabilities();
    SetFingerprintTimes();
    cout << "detection Vessel: " << detectionVessel << endl;
    SetGatewayVessel(detectionVessel);

    injectionVesselID = injectionVessel < m_bloodvessels.size()
                            ? injectionVessel
                            : m_bloodvessels.size() - 1;
    cout << "injection Vessel: " << injectionVesselID << endl;
    if (m_bloodvessels.size() > 1)
        InjectParticles(0, 0, 0, numberOfCancerCells, numberOfTCells,
                        m_bloodvessels[injectionVessel], 0);
    AddCarTCellInjectionToVessel(numberOfCarTCells, injectionVessel,
                                 injectionTime);
}

BloodCircuit::BloodCircuit(unsigned int numberOfParticles,
                           unsigned int numberOfCollectors,
                           unsigned int numberOfLocators,
                           unsigned int injectionVessel,
                           shared_ptr<Printer> printer,
                           unsigned int particleMode) {
    // initialise map with bloodvesselinformation
    m_bloodvessels = map<int, shared_ptr<BloodVessel>>();
    this->printer = printer;
    ReadInBloodCircuit(vasculatureFile);
    ApplyTransitTimes();
    ApplyDiameters();
    ConnectBloodVessels();
    SetTransitionProbabilities();
    cout << "load CSV - transitions" << endl;
    SetFingerprintTimes();

    injectionVesselID = injectionVessel < m_bloodvessels.size()
                            ? injectionVessel
                            : m_bloodvessels.size() - 1;
    if (m_bloodvessels.size() > 1) {
        InjectParticles(numberOfParticles, numberOfCollectors, numberOfLocators,
                        0, 0, m_bloodvessels[injectionVesselID], particleMode);
    }
}

shared_ptr<BloodCircuit> BloodCircuit::BeginSimulation(
    unsigned int simulationDuration, unsigned int numOfParticles,
    unsigned int injectionVessel, unsigned int numOfCollectors,
    unsigned int numOfLocators, unsigned int particleMode,
    bool isDeterministic) {
    Randomizer::InitRandomizer(isDeterministic, randomSeed);
    shared_ptr<Printer> printNano =
        make_shared<Printer>(particleMode, simOutputFile, gwOutputFile);
    // Create the bloodcircuit (the number of locators was passed as the
    // number of collectors before)
    shared_ptr<BloodCircuit> circuit = make_shared<BloodCircuit>(
        numOfParticles, numOfCollectors, numOfLocators, injectionVessel,
        printNano, particleMode);
    // Get the map of the bloodcircuit
    map<int, shared_ptr<BloodVessel>> circuitMap = circuit->GetBloodCircuit();
    if (circuitMap.size() <= 1) {
        cout << "Not enough vessels for simulation! Please check "
             << circuit->vasculatureFile << endl;
        return nullptr;
    }
    return circuit;
}

shared_ptr<BloodCircuit> BloodCircuit::CancerSimulation(
    unsigned int numCancerCells, unsigned int numCarTCells,
    unsigned int numTCells, unsigned int simulationDuration,
    unsigned int injectionTime, unsigned int injectionVessel,
    unsigned int detectionVessel, bool isDeterministic, string simFile,
    string gwFile) {
    try {
        Randomizer::InitRandomizer(isDeterministic, randomSeed);
        IDCounter::InitIDCounter();
        shared_ptr<Printer> printNano =
            make_shared<Printer>(0, simFile, gwFile);

        // setup bloodcircuit
        shared_ptr<BloodCircuit> circuit = make_shared<BloodCircuit>(
            numCancerCells, numCarTCells, numTCells, injectionVessel,
            detectionVessel, injectionTime, printNano);

        map<int, shared_ptr<BloodVessel>> circuitMap =
            circuit->GetBloodCircuit();

        if (circuitMap.size() <= 1) {
            cout << "Not enough vessels for simulation! Please check "
                 << circuit->vasculatureFile << endl;
            return nullptr;
        }
        return circuit;
    } catch (const exception &e) {
        cout << "Exception " << e.what() << endl;
        return nullptr;
    }
}

BloodCircuit::~BloodCircuit() {
    m_bloodvessels.clear();
    printer->~Printer();
}

map<int, shared_ptr<BloodVessel>> BloodCircuit::GetBloodCircuit() {
    return m_bloodvessels;
}

Position
BloodCircuit::CalcDirectionVectorNorm(shared_ptr<BloodVessel> m_bloodvessel) {
    Position start = m_bloodvessel->GetStartPositionBloodVessel();
    Position end = m_bloodvessel->GetStopPositionBloodVessel();
    double x = end.x - start.x;
    double y = end.y - start.y;
    double z = end.z - start.z;
    double vectorLength = sqrt(pow(x, 2) + pow(y, 2) + pow(z, 2));
    x = x / vectorLength;
    y = y / vectorLength;
    z = z / vectorLength;
    return Position(x, y, z);
}

void BloodCircuit::InjectParticles(int numberOfParticles,
                                   int numberOfNanocollectors,
                                   int numberOfNanolocators,
                                   int numberOfCancerCells, int numberOfTCells,
                                   shared_ptr<BloodVessel> bloodvessel,
                                   int particleMode) {
    // Nanocollectors and -locators are injected in addition to the plain
    // particles, so their number is independent of numberOfParticles (the
    // fingerprinting runs of the TMBMC paper used no plain particles).
    if ((numberOfNanocollectors > 0 || numberOfNanolocators > 0) &&
        m_fingerprint_organs.empty())
        throw runtime_error("Nanocollectors/-locators need target organs from "
                            "a fingerprint file (" +
                            fingerprintFile + ")");

    cout << "Starting first injections" << endl;
    int nanobotGroupSize = 1;
    shared_ptr<RandomStream> distribute_randomly =
        Randomizer::GetNewRandomStream(0, bloodvessel->GetNumberOfStreams());
    Position m_coordinateStart = bloodvessel->GetStartPositionBloodVessel();
    int intervall = (numberOfParticles >= nanobotGroupSize)
                        ? div(numberOfParticles, nanobotGroupSize).quot
                        : numberOfParticles;

    Position m_direction = CalcDirectionVectorNorm(bloodvessel);
    Position directionIntervall = Position(m_direction.x / nanobotGroupSize,
                                           m_direction.y / nanobotGroupSize,
                                           m_direction.z / nanobotGroupSize);
    unsigned int group = 0;

    switch (particleMode) {
    case 1: // Particle mode LDL Cholesterol
        cout << "---> Particles" << endl;
        // release particles from the liver Organ 36
        for (int i = 1; i <= 100; ++i) {
            AddNanoparticle(36, 2.32, 0.2,
                            floor(distribute_randomly->GetValue()));
        }
        break;
    case 2: // Particle mode liquid biopsy breast
        cout << "---> Particles" << endl;
        // release particles from the breast Organ 24
        for (int i = 1; i <= 160000; ++i) {
            AddNanoparticle(24, 4.71, 0.01,
                            floor(distribute_randomly->GetValue()));
        }
        break;
    default:
        break;
    }

    // Distribute Nanocollectors at the beginning of the start vessel.
    if (numberOfNanocollectors > 0) {
        cout << "---> Collectors" << endl;
        for (int i = 1; i <= numberOfNanocollectors; ++i)
            AddNanocollector(floor(distribute_randomly->GetValue()),
                             bloodvessel,
                             Position(m_coordinateStart.x, m_coordinateStart.y,
                                      m_coordinateStart.z),
                             i);
    }
    // Distribute Nanolocators at the beginning of the start vessel.
    if (numberOfNanolocators > 0) {
        cout << "---> Locators" << endl;
        for (int i = 1; i <= numberOfNanolocators; ++i)
            AddNanolocator(floor(distribute_randomly->GetValue()), bloodvessel,
                           Position(m_coordinateStart.x, m_coordinateStart.y,
                                    m_coordinateStart.z),
                           i);
    }
    // Distribute cancer cells uniformly
    if (numberOfCancerCells > 0) {
        cout << "---> Cancer cells" << endl;
        int bloodcircuitSize = m_bloodvessels.size();
        for (int i = 1; i <= numberOfCancerCells; ++i) {
            unsigned int vesselID = (i % bloodcircuitSize) + 1;
            AddCancerCell(vesselID, floor(distribute_randomly->GetValue()));
        }
    }
    // Distribute healthy T cells uniformly
    if (numberOfTCells > 0) {
        cout << "---> T cells" << endl;
        int bloodcircuitSize = m_bloodvessels.size();
        for (int i = 1; i <= numberOfTCells; ++i) {
            unsigned int vesselID = (i % bloodcircuitSize) + 1;
            AddTCell(vesselID, floor(distribute_randomly->GetValue()));
        }
    }
    // Distribute Particles in groups over the beginning of the start
    // vessel.
    if (numberOfParticles > 0)
        cout << "---> Bots" << endl;
    for (int i = 1; i <= numberOfParticles; ++i) {
        group = (i - 1) / intervall;
        AddParticle(
            floor(distribute_randomly->GetValue()), bloodvessel,
            Position(m_coordinateStart.x + (directionIntervall.x * group),
                     m_coordinateStart.y + (directionIntervall.y * group),
                     m_coordinateStart.z + (directionIntervall.z * group)));
    }
    // Print Particles in csv-file.
    bloodvessel->PrintParticlesOfVessel();
}

void BloodCircuit::AddParticle(int streamID,
                               shared_ptr<BloodVessel> bloodvessel,
                               Position location) {
    shared_ptr<Particle> tempNB = make_shared<Particle>();
    tempNB->SetParticleID(GetNextParticleID());
    tempNB->SetShouldChange(false);
    tempNB->SetPosition(location);
    bloodvessel->AddParticleToStream(streamID, tempNB);
}

void BloodCircuit::AddNanocollector(int streamID,
                                    shared_ptr<BloodVessel> bloodvessel,
                                    Position location, int counter) {
    shared_ptr<Nanocollector> tempNB = make_shared<Nanocollector>();
    tempNB->SetParticleID(GetNextParticleID());
    tempNB->SetShouldChange(false);
    tempNB->SetPosition(location);
    tempNB->SetTargetOrgan(
        m_fingerprint_organs[counter % m_fingerprint_organs.size()]);
    bloodvessel->AddParticleToStream(streamID, tempNB);
}

void BloodCircuit::AddNanolocator(int streamID,
                                  shared_ptr<BloodVessel> bloodvessel,
                                  Position location, int counter) {
    shared_ptr<NanoLocator> tempNB = make_shared<NanoLocator>();
    tempNB->SetParticleID(GetNextParticleID());
    tempNB->SetShouldChange(false);
    tempNB->SetPosition(location);
    tempNB->SetTargetOrgan(
        m_fingerprint_organs[counter % m_fingerprint_organs.size()]);
    bloodvessel->AddParticleToStream(streamID, tempNB);
}

void BloodCircuit::AddNanoparticle(unsigned int vesselID, double delay,
                                   double detectionRadius, int streamID) {
    shared_ptr<BloodVessel> vessel = m_bloodvessels[vesselID];
    Position coordinateVessel = vessel->GetStartPositionBloodVessel();
    shared_ptr<Nanoparticle> tempNP = make_shared<Nanoparticle>();
    tempNP->SetParticleID(GetNextParticleID());
    tempNP->SetShouldChange(false);
    tempNP->SetPosition(
        Position(coordinateVessel.x, coordinateVessel.y, coordinateVessel.z));
    tempNP->SetDelay(delay);
    tempNP->SetDetectionRadius(detectionRadius);
    vessel->AddParticleToStream(streamID, tempNP);
}

void BloodCircuit::AddCancerCell(unsigned int vesselID, int streamID) {
    shared_ptr<BloodVessel> vessel = m_bloodvessels[vesselID];
    Position coordinateVessel = vessel->GetStartPositionBloodVessel();
    shared_ptr<CancerCell> tempNP = make_shared<CancerCell>();
    tempNP->SetParticleID(GetNextParticleID());
    tempNP->SetShouldChange(false);
    tempNP->SetPosition(
        Position(coordinateVessel.x, coordinateVessel.y, coordinateVessel.z));
    vessel->AddParticleToStream(streamID, tempNP);
}

void BloodCircuit::AddTCell(unsigned int vesselID, int streamID) {
    shared_ptr<BloodVessel> vessel = m_bloodvessels[vesselID];
    Position coordinateVessel = vessel->GetStartPositionBloodVessel();
    shared_ptr<TCell> tempNP = make_shared<TCell>();
    tempNP->SetParticleID(GetNextParticleID());
    tempNP->SetShouldChange(false);
    tempNP->SetPosition(
        Position(coordinateVessel.x, coordinateVessel.y, coordinateVessel.z));
    vessel->AddParticleToStream(streamID, tempNP);
}

void BloodCircuit::AddCarTCell(unsigned int vesselID, int streamID) {
    shared_ptr<BloodVessel> vessel = m_bloodvessels[vesselID];
    Position coordinateVessel = vessel->GetStartPositionBloodVessel();
    shared_ptr<CarTCell> tempNP = make_shared<CarTCell>();
    tempNP->SetParticleID(GetNextParticleID());
    tempNP->SetShouldChange(false);
    tempNP->SetPosition(
        Position(coordinateVessel.x, coordinateVessel.y, coordinateVessel.z));
    vessel->AddParticleToStream(streamID, tempNP);
}

void BloodCircuit::AddCarTCellInjectionToVessel(unsigned int numberOfCarTCells,
                                                unsigned int injectionVessel,
                                                unsigned int injectionTime) {
    cout << numberOfCarTCells << endl;
    cout << injectionVessel << endl;
    cout << injectionTime << endl;
    if (injectionVessel <= 0)
        throw runtime_error("Cannot inject CAR-T cells into vessel with "
                            "negative ID. Given ID: " +
                            injectionVessel);
    if (numberOfCarTCells == 0)
        return;
    if (numberOfCarTCells < 0)
        throw runtime_error("Cannot inject negative number of CAR-T "
                            "cells. Input number was: " +
                            numberOfCarTCells);
    if (injectionTime < 0) {
        throw runtime_error("Cannot inject CAR-T cells at negative time."
                            "Given time: " +
                            injectionTime);
    } else if (injectionTime == 0) {
        shared_ptr<RandomStream> distribute_randomly =
            Randomizer::GetNewRandomStream(
                0, m_bloodvessels[injectionVessel]->GetNumberOfStreams());
        for (unsigned int i = 1; i <= numberOfCarTCells; ++i) {
            AddCancerCell(injectionVessel,
                          floor(distribute_randomly->GetValue()));
        }
    } else {
        m_bloodvessels[injectionVessel]->AddCarTCellInjection(
            injectionTime, injectionVessel, numberOfCarTCells);
    }
}

double BloodCircuit::GetSpeedClassOfBloodVesselType(BloodVesselType type) {
    if (type == ARTERY)
        return 10.0;
    else if (type == VEIN)
        return 3.7;
    else // if (type == ORGAN)
        return 1.0;
}

void BloodCircuit::ReadInBloodCircuit(string fileName) {
    // Expected line format (unit cm, decimals allowed):
    //   ID,Kind,x_start,y_start,z_start,x_end,y_end,z_end[,unused...]
    // Kind: 0 = artery, 1 = vein, 2 = organ / capillary transition.
    // Columns after the eighth are ignored. Empty lines are skipped.
    // Any malformed line aborts loading with an error naming the line.
    cout << "Loading flow network from: " << fileName << endl;
    std::ifstream infile{fileName};
    if (!infile.good())
        throw runtime_error("NO VALID CSV FILE FOUND! Please provide a valid "
                            "'vasculatures.csv' (" +
                            fileName + ")");
    const unsigned int requiredValues = 8;
    std::string line;
    unsigned int lineNumber = 0;
    while (std::getline(infile, line)) {
        lineNumber++;
        if (line.find_first_not_of(" \t\r,") == std::string::npos)
            continue; // empty line
        std::stringstream lineStream(line);
        std::string buffer;
        std::vector<double> numbers;
        while (numbers.size() < requiredValues &&
               std::getline(lineStream, buffer, ',')) {
            size_t parsed = 0;
            double value = 0;
            try {
                value = std::stod(buffer, &parsed);
            } catch (const exception &) {
                parsed = 0;
            }
            if (parsed == 0 ||
                buffer.find_first_not_of(" \t\r", parsed) !=
                    std::string::npos)
                throw runtime_error(fileName + ":" + to_string(lineNumber) +
                                    ": not a number: '" + buffer + "'");
            numbers.push_back(value);
        }
        if (numbers.size() < requiredValues)
            throw runtime_error(fileName + ":" + to_string(lineNumber) +
                                ": expected at least 8 values, found " +
                                to_string(numbers.size()));
        int id = (int)numbers[0];
        int kind = (int)numbers[1];
        if (id != numbers[0] || kind != numbers[1] || kind < 0 || kind > 2)
            throw runtime_error(fileName + ":" + to_string(lineNumber) +
                                ": invalid ID or Kind");
        if (m_bloodvessels.count(id))
            throw runtime_error(fileName + ":" + to_string(lineNumber) +
                                ": duplicate vessel ID " + to_string(id));
        AddVesselData(id, (BloodVesselType)kind,
                      Position(numbers[2], numbers[3], numbers[4]),
                      Position(numbers[5], numbers[6], numbers[7]));
    }
    // The simulator addresses vessels by ID 1..N.
    for (unsigned int i = 1; i <= m_bloodvessels.size(); i++)
        if (!m_bloodvessels.count(i))
            throw runtime_error("Vessel IDs must be consecutive from 1, "
                                "missing ID " +
                                to_string(i));
    cout << "bloodcircuit loaded from " << fileName << " ("
         << m_bloodvessels.size() << " vessels)" << endl;
}

void BloodCircuit::ApplyTransitTimes() {
    // Kind-2 segments (organs, capillary transitions) are crossed in a fixed
    // time, independent of their geometric length. In the 95-vessel model
    // every organ is 4 cm long, so 4 s equals the former 1 cm/s.
    unsigned int kind2 = 0;
    for (auto &[id, vessel] : m_bloodvessels)
        if (vessel->GetBloodVesselType() == ORGAN) {
            vessel->SetTransitTime(kind2TransitTime);
            kind2++;
        }
    for (int id : heartVessels) {
        if (!m_bloodvessels.count(id))
            throw runtime_error("heart vessel " + to_string(id) +
                                " does not exist");
        m_bloodvessels[id]->SetTransitTime(heartTransitTime);
    }
    cout << "transit times: " << kind2 << " Kind-2 segments "
         << kind2TransitTime << " s, " << heartVessels.size()
         << " heart vessels " << heartTransitTime << " s" << endl;
    if (transitTimeFile.empty())
        return;
    ifstream in(transitTimeFile);
    if (!in)
        throw runtime_error("cannot open transit time file " +
                            transitTimeFile);
    string line;
    int colId = -1, colTime = -1;
    unsigned int n = 0, lineNo = 0;
    while (getline(in, line)) {
        lineNo++;
        if (line.empty() || line[0] == '#')
            continue;
        vector<string> cells;
        stringstream ss(line);
        string cell;
        while (getline(ss, cell, ','))
            cells.push_back(cell);
        if (colId < 0) { // header
            for (unsigned int i = 0; i < cells.size(); i++) {
                if (cells[i] == "id")
                    colId = i;
                if (cells[i] == "transit_time_s")
                    colTime = i;
            }
            if (colId < 0 || colTime < 0)
                throw runtime_error(transitTimeFile +
                                    ": header needs id and transit_time_s");
            continue;
        }
        if ((int)cells.size() <= max(colId, colTime))
            throw runtime_error(transitTimeFile + " line " +
                                to_string(lineNo) + ": too few columns");
        int id = stoi(cells[colId]);
        double t = stod(cells[colTime]);
        if (!m_bloodvessels.count(id))
            throw runtime_error(transitTimeFile + " line " +
                                to_string(lineNo) + ": unknown vessel " +
                                to_string(id));
        m_bloodvessels[id]->SetTransitTime(t);
        n++;
    }
    cout << "transit times from " << transitTimeFile << ": " << n
         << " vessels" << endl;
}

void BloodCircuit::ApplyDiameters() {
    // The 21 streams sit on a grid with offsets up to (2, 1) grid units;
    // with width w the outermost stream lies at sqrt(5)/4 w from the axis,
    // i.e. at 0.89 of the radius for w = 0.8 d.
    if (diameterFile.empty())
        return;
    ifstream in(diameterFile);
    if (!in)
        throw runtime_error("cannot open diameter file " + diameterFile);
    string line;
    int colId = -1, colD = -1;
    unsigned int n = 0, lineNo = 0;
    while (getline(in, line)) {
        lineNo++;
        if (line.empty() || line[0] == '#')
            continue;
        vector<string> cells;
        stringstream ss(line);
        string cell;
        while (getline(ss, cell, ','))
            cells.push_back(cell);
        if (colId < 0) { // header
            for (unsigned int i = 0; i < cells.size(); i++) {
                if (cells[i] == "id")
                    colId = i;
                if (cells[i] == "diameter_cm")
                    colD = i;
            }
            if (colId < 0 || colD < 0)
                throw runtime_error(diameterFile +
                                    ": header needs id and diameter_cm");
            continue;
        }
        if ((int)cells.size() <= max(colId, colD))
            throw runtime_error(diameterFile + " line " + to_string(lineNo) +
                                ": too few columns");
        int id = stoi(cells[colId]);
        double d = stod(cells[colD]);
        if (!m_bloodvessels.count(id))
            throw runtime_error(diameterFile + " line " + to_string(lineNo) +
                                ": unknown vessel " + to_string(id));
        if (d <= 0)
            throw runtime_error(diameterFile + " line " + to_string(lineNo) +
                                ": diameter must be > 0");
        m_bloodvessels[id]->SetVesselWidth(STREAM_WIDTH_FACTOR * d);
        m_bloodvessels[id]->UpdateStreamOffsets();
        n++;
    }
    cout << "stream widths from " << diameterFile << ": " << n << " vessels"
         << endl;
}

void BloodCircuit::AddVesselData(int id, BloodVesselType type, Position start,
                                 Position stop) {
    shared_ptr<BloodVessel> vessel = make_shared<BloodVessel>();
    vessel->SetBloodVesselID(id);
    vessel->SetBloodVesselType(type);
    vessel->SetStartPositionBloodVessel(start);
    vessel->SetStopPositionBloodVessel(stop);
    vessel->SetVesselWidth(0.25);
    vessel->SetPrinter(printer);
    // Init BloodVessel: Calculate length and angle & velocity.
    vessel->InitBloodstreamLengthAngleAndVelocity(
        GetSpeedClassOfBloodVesselType(type));
    m_bloodvessels[id] = vessel;
    cout << "New Vessel(" + to_string(id) + "," + to_string(type) + "," +
                to_string(start.x) + "," + to_string(start.y) + "," +
                to_string(start.z) + "," + to_string(stop.x) + "," +
                to_string(stop.y) + "," + to_string(stop.z) + ")"
         << endl;
}

void BloodCircuit::InitialiseBloodVessels(int vesseldata[][8],
                                          unsigned int count) {
    for (unsigned int i = 0; i < count; i++)
        AddVesselData(
            vesseldata[i][0], (BloodVesselType)vesseldata[i][1],
            Position(vesseldata[i][2], vesseldata[i][3], vesseldata[i][4]),
            Position(vesseldata[i][5], vesseldata[i][6], vesseldata[i][7]));
}

void BloodCircuit::ConnectBloodVessels() {
    // Vessel j follows vessel i if the start point of j equals the end point
    // of i exactly. The CSV files are written with fixed decimals, so equal
    // text gives equal doubles. Following vessels are added in ascending ID
    // order, which keeps the order the transitions file refers to.
    unsigned int count = m_bloodvessels.size();
    cout << "connecting " << count << " vessels";
    map<tuple<double, double, double>, vector<unsigned int>> startsAt;
    for (unsigned int j = 1; j <= count; j++) {
        Position s = m_bloodvessels[j]->GetStartPositionBloodVessel();
        startsAt[make_tuple(s.x, s.y, s.z)].push_back(j);
    }
    vector<unsigned int> deadEnds;
    unsigned int branching = 0;
    for (unsigned int i = 1; i <= count; i++) {
        // Make sure that initially all BloodVessels have no Fingerprint
        // Formation Times
        m_bloodvessels[i]->SetFingerprintFormationTime(0);
        Position e = m_bloodvessels[i]->GetStopPositionBloodVessel();
        auto found = startsAt.find(make_tuple(e.x, e.y, e.z));
        if (found == startsAt.end()) {
            deadEnds.push_back(i);
            continue;
        }
        for (unsigned int j : found->second)
            m_bloodvessels[i]->AddNextBloodVessel(m_bloodvessels[j]);
        if (found->second.size() > 1)
            branching++;
    }
    cout << " ... done (" << branching << " branching vessels)" << endl;
    if (!deadEnds.empty()) {
        string ids;
        for (size_t k = 0; k < deadEnds.size() && k < 20; k++)
            ids += " " + to_string(deadEnds[k]);
        throw runtime_error(to_string(deadEnds.size()) +
                            " vessel(s) without following vessel, the "
                            "circulation must be closed. IDs:" +
                            ids + (deadEnds.size() > 20 ? " ..." : ""));
    }
}

void BloodCircuit::SetTransitionProbabilities() {
    // Two formats are accepted:
    // (a) per-successor format, first line "from_id,to_id,probability":
    //       from_id,to_id,p        one line per following vessel
    // (b) legacy format without header (95-vessel model):
    //       id,p1,p2[,]            p1/p2 refer to the following vessels in
    //                              ascending ID order
    // Vessels without entry keep the default (first following vessel 1).
    std::ifstream infile{transitionsFile};
    cout << "loading transitions";
    if (!infile.good()) {
        cout << " ... aborted" << endl;
        cout << "NO VALID CSV FILE FOUND! " << endl;
        cout << "Transitions set to 1 and 0" << endl;
        WarnBranchesWithoutTransitions({});
        return;
    }
    std::string line;
    unsigned int lineNumber = 0;
    bool perSuccessor = false;
    set<int> configured;
    auto fail = [&](const string &msg) {
        throw runtime_error(transitionsFile + ":" + to_string(lineNumber) +
                            ": " + msg);
    };
    while (std::getline(infile, line)) {
        lineNumber++;
        if (lineNumber == 1 && line.rfind("from_id", 0) == 0) {
            perSuccessor = true;
            continue;
        }
        if (line.find_first_not_of(" \t\r,") == std::string::npos)
            continue;
        std::stringstream lineStream(line);
        std::string buffer;
        std::vector<double> numbers;
        while (numbers.size() < 3 && std::getline(lineStream, buffer, ','))
            numbers.push_back(std::stod(buffer));
        if (numbers.size() < 3)
            fail("expected 3 values");
        int id = (int)numbers[0];
        if (!m_bloodvessels.count(id))
            fail("unknown vessel ID " + to_string(id));
        shared_ptr<BloodVessel> vessel = m_bloodvessels[id];
        configured.insert(id);
        if (!perSuccessor) {
            vessel->SetTransition1(numbers[1]);
            vessel->SetTransition2(numbers[2]);
            continue;
        }
        int toId = (int)numbers[1];
        const auto &next = vessel->GetNextBloodVessels();
        unsigned int k = 0;
        while (k < next.size() && next[k]->GetbloodvesselID() != toId)
            k++;
        if (k == next.size())
            fail("vessel " + to_string(toId) + " does not follow vessel " +
                 to_string(id));
        vessel->SetTransition(k, numbers[2]);
    }
    if (perSuccessor) {
        // every listed vessel must have probabilities summing to 1
        for (int id : configured) {
            double sum = 0;
            for (double p : m_bloodvessels[id]->GetTransitions())
                sum += p;
            if (fabs(sum - 1.0) > 1e-6)
                throw runtime_error(transitionsFile + ": probabilities of "
                                    "vessel " +
                                    to_string(id) + " sum to " +
                                    to_string(sum));
        }
    }
    cout << " ... done (" << configured.size() << " vessels)" << endl;
    WarnBranchesWithoutTransitions(configured);
}

void BloodCircuit::WarnBranchesWithoutTransitions(const set<int> &configured) {
    vector<int> missing;
    for (auto &[id, vessel] : m_bloodvessels)
        if (vessel->GetNextBloodVessels().size() > 1 && !configured.count(id))
            missing.push_back(id);
    if (missing.empty())
        return;
    cout << "WARNING: " << missing.size()
         << " branching vessel(s) without transition probabilities, all "
            "particles take the first following vessel:";
    for (size_t k = 0; k < missing.size() && k < 20; k++)
        cout << " " << missing[k];
    cout << (missing.size() > 20 ? " ..." : "") << endl;
}

void BloodCircuit::SetFingerprintTimes() {
    // One line per fingerprint tissue: organ_id, formation_time_s[, further
    // vessel IDs of the same tissue]. organ_id is the vessel that holds the
    // message; nanodevices target it, and all listed vessels count as it.
    std::ifstream infile{fingerprintFile};
    cout << "loading fingerprint times";
    if (!infile.good()) {
        cout << " ... aborted" << endl;
        cout << "NO VALID CSV FILE FOUND! " << endl;
        cout << "Fingerprint times not added" << endl;
        return;
    }
    std::string line;
    while (std::getline(infile, line)) {
        std::vector<std::string> fields;
        std::stringstream ss(line);
        std::string field;
        while (std::getline(ss, field, ','))
            if (field.find_first_not_of(" \t\r") != std::string::npos)
                fields.push_back(field);
        if (fields.empty())
            continue;
        if (fields.size() < 2)
            throw runtime_error("fingerprint file " + fingerprintFile +
                                ": need organ_id,formation_time in: " + line);
        int organ = std::stoi(fields[0]);
        double time = std::stod(fields[1]);
        if (m_bloodvessels.count(organ) == 0)
            throw runtime_error("fingerprint file: unknown vessel " +
                                to_string(organ));
        shared_ptr<BloodVessel> site = m_bloodvessels[organ];
        site->SetFingerprintFormationTime(time);
        m_fingerprint_organs.push_back(organ);
        for (size_t k = 2; k < fields.size(); k++) {
            int member = std::stoi(fields[k]);
            if (m_bloodvessels.count(member) == 0)
                throw runtime_error("fingerprint file: unknown vessel " +
                                    to_string(member));
            m_bloodvessels[member]->SetFingerprintFormationTime(time);
            m_bloodvessels[member]->SetFingerprintSite(site.get());
        }
    }
    cout << " ... done (" << m_fingerprint_organs.size() << " tissues)"
         << endl;
}

void BloodCircuit::SetGatewayVessel(int detectionVesselID) {
    m_bloodvessels[detectionVesselID]->SetIsGatewayVessel(true);
}

void BloodCircuit::PrintParticles() {
    for (int i = 0; i < m_bloodvessels.size(); i++) {
        if (m_bloodvessels[i] == 0)
            continue;
        auto particles = m_bloodvessels[i]->GetParticles();
        auto id_vessel = m_bloodvessels[i]->GetbloodvesselID();
        printer->PrintParticles(particles, id_vessel);
    }
}

void BloodCircuit::PrintStatistics() {
    int cancerCells = 0;
    int carTCells = 0;
    for (int i = 0; i < m_bloodvessels.size(); i++) {
        cancerCells += m_bloodvessels[i]->CountCancerCells();
        carTCells += m_bloodvessels[i]->CountCarTCells();
    }
    cout << "Cancer Cells: " << cancerCells << ", CAR-T Cells: " << carTCells
         << endl;
}

unsigned int BloodCircuit::GetNextParticleID() {
    return IDCounter::GetNextParticleID();
}
} // namespace bloodcircuit
