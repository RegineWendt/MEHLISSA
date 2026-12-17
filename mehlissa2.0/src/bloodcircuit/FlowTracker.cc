#include "FlowTracker.h"
#include <stdexcept>

namespace bloodcircuit {

bool FlowTracker::enabled = false;
int FlowTracker::leftHeart = 0;
int FlowTracker::rightHeart = 0;
std::set<int> FlowTracker::heart;
std::map<int, FlowTracker::ParticleState> FlowTracker::particles;
std::map<int, long> FlowTracker::entries;
std::map<int, double> FlowTracker::firstEntry;
std::ofstream FlowTracker::halfCircuits;
std::string FlowTracker::entriesPath;
std::set<int> FlowTracker::eventVessels;
std::ofstream FlowTracker::events;

void FlowTracker::EnableEvents(const std::string &eventFile,
                               const std::vector<int> &vessels) {
    events.open(eventFile, std::ios::out | std::ios::trunc);
    if (!events.good())
        throw std::runtime_error("cannot write " + eventFile);
    events << "particle,vessel,t\n";
    eventVessels = std::set<int>(vessels.begin(), vessels.end());
}

void FlowTracker::Enable(const std::string &halfCircuitFile,
                         const std::string &entriesFile, int leftHeartVessel,
                         int rightHeartVessel,
                         const std::vector<int> &heartVessels) {
    halfCircuits.open(halfCircuitFile, std::ios::out | std::ios::trunc);
    if (!halfCircuits.good())
        throw std::runtime_error("cannot write " + halfCircuitFile);
    halfCircuits << "particle,from_pump,to_pump,t_start,t_end,duration,"
                    "kind2_passed,first_kind2,last_kind2\n";
    entriesPath = entriesFile;
    leftHeart = leftHeartVessel;
    rightHeart = rightHeartVessel;
    heart = std::set<int>(heartVessels.begin(), heartVessels.end());
    enabled = true;
}

void FlowTracker::Enter(int particleID, int vesselID, bool isKind2,
                        double t) {
    if (!enabled)
        return;
    if (entries[vesselID]++ == 0)
        firstEntry[vesselID] = t;
    if (eventVessels.count(vesselID))
        events << particleID << "," << vesselID << "," << t << "\n";
    ParticleState &s = particles[particleID];
    if (vesselID == leftHeart || vesselID == rightHeart) {
        // a half circuit ends at the other pump; the first pump entry of a
        // particle only starts the bookkeeping
        if (s.lastPump != 0 && s.lastPump != vesselID)
            halfCircuits << particleID << "," << s.lastPump << ","
                         << vesselID << "," << s.lastPumpTime << "," << t
                         << "," << t - s.lastPumpTime << "," << s.kind2Passed
                         << "," << s.firstKind2 << "," << s.lastKind2
                         << "\n";
        s.lastPump = vesselID;
        s.lastPumpTime = t;
        s.kind2Passed = 0;
        s.firstKind2 = 0;
        s.lastKind2 = 0;
    } else if (isKind2 && !heart.count(vesselID)) {
        if (s.kind2Passed == 0)
            s.firstKind2 = vesselID;
        s.kind2Passed++;
        s.lastKind2 = vesselID;
    }
}

void FlowTracker::Finish() {
    if (!enabled)
        return;
    halfCircuits.close();
    if (events.is_open())
        events.close();
    std::ofstream out(entriesPath, std::ios::out | std::ios::trunc);
    out << "vessel,entries,first_entry\n";
    for (auto &[id, n] : entries)
        out << id << "," << n << "," << firstEntry[id] << "\n";
    enabled = false;
}

} // namespace bloodcircuit
