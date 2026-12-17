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

#ifndef H_RANDOMIZER_
#define H_RANDOMIZER_

#include "RandomStream.h"
#include <cstdint>
#include <iostream>
#include <memory>
#include <random>

using namespace std;

namespace utils {
class Randomizer {
private:
public:
    // Seeds the global generator. Deterministic runs use the given seed; the
    // default (mt19937::default_seed = 5489) reproduces earlier outputs,
    // which always ran with the default-constructed generator. Otherwise
    // the seed is drawn from std::random_device and printed.
    static void InitRandomizer(bool isDeterministic,
                               unsigned int seed = mt19937::default_seed);

    // seed of the current run
    static unsigned int GetSeed();

    // Will return either true or false randomly
    static bool GetRandomBoolean();

    // Will return a random value between 0 and 1.
    static double GetRandomValue();

    static double GetRandomValue(double min, double max);

    static int GetRandomIntegerValue(int min, int max);

    static shared_ptr<RandomStream> GetNewRandomStream(double min, double max);
};
}; // namespace utils
#endif
