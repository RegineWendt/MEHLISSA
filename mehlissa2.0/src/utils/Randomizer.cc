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

#include "Randomizer.h"

namespace utils {
static unsigned int m_seed;
static mt19937 rnd_stream;
static uniform_real_distribution stream_bool;
static uniform_real_distribution stream_0_1;

void Randomizer::InitRandomizer(bool isDeterministic, unsigned int seed) {
    // Before, local variables shadowed the static generator here, so the
    // seed had no effect and every run used the default state.
    if (isDeterministic == true) {
        m_seed = seed;
    } else {
        std::random_device rnd = std::random_device();
        m_seed = rnd();
    }
    rnd_stream.seed(m_seed);
    stream_bool = uniform_real_distribution(0.0, 1.0);
    stream_0_1 = uniform_real_distribution(0.0, 1.0);
    cout << "random seed: " << m_seed << endl;
}

unsigned int Randomizer::GetSeed() { return m_seed; }

bool Randomizer::GetRandomBoolean() {
    double value = stream_bool(rnd_stream);
    return value >= 0.5;
}

double Randomizer::GetRandomValue() {
    double value = stream_0_1(rnd_stream);
    return value;
}

double Randomizer::GetRandomValue(double min, double max) {
    double value = stream_0_1(rnd_stream);
    value *= max;
    value += min;
    return value;
}

int Randomizer::GetRandomIntegerValue(int min, int max) {
    double value = stream_0_1(rnd_stream);
    if (value == 1)
        value = value - 0.01;
    value *= max + 1;
    value += min;
    return std::floor(value);
}

shared_ptr<RandomStream> Randomizer::GetNewRandomStream(double min,
                                                        double max) {
    shared_ptr<RandomStream> rs = make_shared<RandomStream>(m_seed, min, max);
    return rs;
}
} // namespace utils
