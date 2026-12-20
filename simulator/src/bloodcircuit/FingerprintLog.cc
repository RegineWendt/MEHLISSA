#include "FingerprintLog.h"
#include <stdexcept>

namespace bloodcircuit {

bool FingerprintLog::enabled = false;
std::ofstream FingerprintLog::out;
std::set<int> FingerprintLog::readout;
std::set<std::pair<int, int>> FingerprintLog::arrived;

void FingerprintLog::Enable(const std::string &file,
                            const std::vector<int> &readoutVessels) {
    out.open(file);
    if (!out.good())
        throw std::runtime_error("cannot write fingerprint log " + file);
    out << "time_s,event,particle,vessel,organ\n";
    readout = std::set<int>(readoutVessels.begin(), readoutVessels.end());
    enabled = true;
}

void FingerprintLog::Event(double t, const char *event, int particle,
                           int vessel, int organ) {
    if (enabled)
        out << t << "," << event << "," << particle << "," << vessel << ","
            << organ << "\n";
}

void FingerprintLog::Arrive(double t, int particle, int vessel, int organ) {
    if (!enabled || readout.count(vessel) == 0)
        return;
    if (arrived.insert({particle, vessel}).second)
        Event(t, "arrive", particle, vessel, organ);
}

void FingerprintLog::Finish() {
    if (enabled)
        out.close();
    enabled = false;
}

} // namespace bloodcircuit
