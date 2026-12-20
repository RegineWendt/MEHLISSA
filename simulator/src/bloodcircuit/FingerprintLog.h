/*
 * Event log for the proteome fingerprinting scenario (optional, off by
 * default). Replaces the full particle CSV for long runs with many
 * nanodevices. One line per event: time_s,event,particle,vessel,organ
 *   release  - a Nanolocator releases its tiles in its target organ
 *   ready    - the message molecule in an organ has formed
 *   collect  - a Nanocollector picks up the message of its target organ
 *   arrive   - a loaded Nanocollector enters a readout vessel (first entry
 *              per collector and vessel), e.g. the wrist
 */
#ifndef CLASS_FINGERPRINTLOG_
#define CLASS_FINGERPRINTLOG_

#include <fstream>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace bloodcircuit {

class FingerprintLog {
public:
    static void Enable(const std::string &file,
                       const std::vector<int> &readoutVessels);
    static bool IsEnabled() { return enabled; }
    static void Event(double t, const char *event, int particle, int vessel,
                      int organ);
    // Logs "arrive" if vessel is a readout vessel and this collector has
    // not entered it before.
    static void Arrive(double t, int particle, int vessel, int organ);
    static void Finish();

private:
    static bool enabled;
    static std::ofstream out;
    static std::set<int> readout;
    static std::set<std::pair<int, int>> arrived; // (particle, vessel)
};

} // namespace bloodcircuit
#endif
