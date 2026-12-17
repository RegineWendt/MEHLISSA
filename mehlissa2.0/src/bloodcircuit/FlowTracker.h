/*
 * Plausibility logging for body models (optional, off by default).
 *
 * Records
 *  - how often each vessel is entered by a particle, and
 *  - half circuits: the passage of a particle from one heart pump to the
 *    other (left -> right = systemic, right -> left = pulmonary), with its
 *    duration and the number of Kind-2 segments (organs, capillary
 *    transitions; heart vessels excluded) passed on the way.
 * A plausible closed circulation passes exactly one capillary bed per half
 * circuit. Half circuits without Kind-2 passage point to short circuits
 * (arteriovenous shortcuts) in the model.
 * Optionally every entry into selected vessels is written as an event
 * (particle, vessel, time), e.g. for bolus arrival curves.
 */
#ifndef CLASS_FLOWTRACKER_
#define CLASS_FLOWTRACKER_

#include <fstream>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace bloodcircuit {

class FlowTracker {
public:
    // Enables logging. Half circuits are written to halfCircuitFile while
    // the simulation runs, vessel entries to entriesFile by Finish().
    static void Enable(const std::string &halfCircuitFile,
                       const std::string &entriesFile, int leftHeartVessel,
                       int rightHeartVessel,
                       const std::vector<int> &heartVessels);

    static bool IsEnabled() { return enabled; }

    // Writes every entry into one of the given vessels to eventFile.
    static void EnableEvents(const std::string &eventFile,
                             const std::vector<int> &vessels);

    // A particle enters a vessel at simulation time t (s).
    static void Enter(int particleID, int vesselID, bool isKind2, double t);

    // Writes the vessel entry counts and closes the files.
    static void Finish();

private:
    struct ParticleState {
        int lastPump = 0;     // vessel ID of the last heart pump entered
        double lastPumpTime = 0;
        int kind2Passed = 0;  // Kind-2 segments since the last pump
        int firstKind2 = 0;   // ID of the first Kind-2 segment
        int lastKind2 = 0;    // ID of the last Kind-2 segment
    };
    static bool enabled;
    static int leftHeart;
    static int rightHeart;
    static std::set<int> heart;
    static std::map<int, ParticleState> particles;
    static std::map<int, long> entries;
    static std::map<int, double> firstEntry; // time of the first entry
    static std::ofstream halfCircuits;
    static std::string entriesPath;
    static std::set<int> eventVessels;
    static std::ofstream events;
};

} // namespace bloodcircuit
#endif
