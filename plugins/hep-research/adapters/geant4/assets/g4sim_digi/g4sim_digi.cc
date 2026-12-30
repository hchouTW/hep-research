// g4sim_digi: the digitization of scintillation bins in C++ (g4sim plan, Section 10.5, S8), built because the Python response pipeline
// cannot meet the throughput budget (g4sim-performance-budget.md). No Geant4: the C++17 standard library and the shared headers.
// Written for this plugin (no example code copied or adapted); LogGamma in Samplers.hh is adapted from CPython (see there).
//
// core/simulation/digitize.py is normative and this follows it draw for draw: per (event, volume) the yield factor; per bin, on the volume
// stream of the scintillation stage at sub-index bin, N_b (Section 10.3) and its multinomial in channel order, then, with timing on, a time
// per detected photon in blocks of 2^15 photons, each block its own key; per channel, cell = volume x channels + channel, the sensor and the
// electronics on their channel streams. The keys come in the job, computed in Python with canonical/1.
//
// Usage: g4sim_digi [--no-times] [--conditions TABLE] JOB BINS CHANNELS_OUT [TIMES_OUT]   or   g4sim_digi --uniforms KEY0 KEY1 EVENT IDENTITY SUB N   or   g4sim_digi --source-sha256
//        g4sim_digi --quantile-draws [--conditions TABLE] JOB BINS HEADER_OUT PHOTONS_OUT UNIFORMS_OUT
//        g4sim_digi --quantile-channels [--conditions TABLE] JOB BINS PE_HEADER PE_IN CHANNELS_OUT
//   JOB       a g4sim-digi-job/1 with its keys (digitize.job_with_keys)
//   BINS      CSV rows event,volume,bin,E_large_MeV,E_small_MeV,n_large (numbers as Python writes them; hex floats are exact)
//   CHANNELS  out: event,volume,channel,photoelectrons,charge,code (code -1 below threshold), sorted by event, volume, channel
//   TIMES     out (with timing on): event,volume,bin,channel,time_ns, sorted by event, volume, bin, channel, in draw order within
//   --no-times  skip the time draws (channel rows do not depend on them: they use their own keys) and take no TIMES_OUT; a bin with a
//             detected photon still gets the checks response.photon_times makes of a mapped transit, and the C++-only limit of
//             64 time blocks does not apply
//   --quantile-draws, --quantile-channels  the two C++ steps of coupling quantile (coupled_digitize of g4sim_simcal_eval.py), around the
//             binomial quantiles Python computes with scipy: mode 1 writes N_b and the channel uniforms of every bin, mode 2 reads the
//             per-channel photoelectrons and writes CHANNELS as above. Binary int64 and float64 little-endian files (see QuantileDraws).
//   --conditions TABLE  the side table of a job whose `conditions` Python has resolved (its marker conditions_table): per event its
//             IOV segment, per (segment, volume, channel) the gain, threshold and dead flag (see ReadConditions). C++ never parses a
//             snapshot or an event time; a job with the marker and no table, a table without the marker, or a table that does not
//             match the marker exits 2.
// A continuous value is written as the 16 hex digits of its IEEE 754 bits, exact and much cheaper than %a: a time row per detected photon
// made printing the larger part of the work (digitize.py's from_bits reads it).
// --source-sha256 prints the build identity as one JSON line: the source hash of sources.txt (passed by CMakeLists.txt; "unset" in a build
// that does not pass it), the compiler and its version, and the declared FP contraction (G4SIM_DIGI_FP_CONTRACT; "unknown" if undeclared).
// Exit 0 done, 2 bad input. Compile with -ffp-contract=off and without -ffast-math (Samplers.hh, Philox.hh).
#include <algorithm>
#include <charconv>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <limits>
#include <map>
#include <memory>
#include <set>
#include <sstream>
#include <string>
#include <tuple>
#include <vector>

#include "MiniJson.hh"
#include "Samplers.hh"

#ifdef __FAST_MATH__
#error "g4sim_digi must not be compiled with -ffast-math: it follows core/simulation/digitize.py bit for bit"
#endif
#ifndef G4SIM_DIGI_SOURCE_SHA256
#define G4SIM_DIGI_SOURCE_SHA256 "unset"
#endif
#ifndef G4SIM_DIGI_FP_CONTRACT
#define G4SIM_DIGI_FP_CONTRACT unknown
#endif
#define G4SIM_DIGI_TEXT(token) #token
#define G4SIM_DIGI_STRING(token) G4SIM_DIGI_TEXT(token)

using minijson::Value;

namespace {

constexpr long long kPhotonBlock = 1LL << 15;
constexpr double kPoissonLimit = 10.0;
constexpr double kPoissonMeanLimit = 1e12;  // rng.POISSON_MEAN_LIMIT: above it rounding decides the PTRS acceptance test and the draws are too wide
constexpr double kRoundingVariance = 1.0 / 12.0;

// Rows go through one buffer; integers by std::to_chars and doubles as their bits, so no printf format is parsed per photon
class RowWriter {
 public:
  explicit RowWriter(const std::string& path) : fOut(std::fopen(path.c_str(), "w")) {
    if (!fOut) throw std::runtime_error("cannot write " + path);
    fBuffer.reserve(1 << 20);
  }
  ~RowWriter() {
    if (fOut) std::fclose(fOut);  // only after a failure: Close reports errors
  }
  void Close() {
    Flush();
    const bool failed = std::ferror(fOut) != 0;
    const int closed = std::fclose(fOut);
    fOut = nullptr;  // closed once, whatever happens next: the destructor must not close it again
    if (closed != 0 || failed) throw std::runtime_error("writing an output file failed");
  }
  RowWriter& Int(long long value) {
    char text[24];
    const auto end = std::to_chars(text, text + sizeof text, value).ptr;
    fBuffer.append(text, end);
    fBuffer.push_back(',');
    return *this;
  }
  RowWriter& Unsigned(unsigned long long value) {
    char text[24];
    const auto end = std::to_chars(text, text + sizeof text, value).ptr;
    fBuffer.append(text, end);
    fBuffer.push_back(',');
    return *this;
  }
  RowWriter& Bits(double value) {
    std::uint64_t bits;
    std::memcpy(&bits, &value, sizeof bits);
    static const char* digits = "0123456789abcdef";
    for (int shift = 60; shift >= 0; shift -= 4) fBuffer.push_back(digits[(bits >> shift) & 0xF]);
    fBuffer.push_back(',');
    return *this;
  }
  void End() {
    fBuffer.back() = '\n';
    if (fBuffer.size() > (1u << 20)) Flush();
  }

 private:
  void Flush() {
    if (std::fwrite(fBuffer.data(), 1, fBuffer.size(), fOut) != fBuffer.size()) throw std::runtime_error("writing an output file failed");
    fBuffer.clear();
  }
  std::FILE* fOut;
  std::string fBuffer;
};

struct Bin {
  double large = 0, small = 0;
  long long steps = 0;
};

// Strict field parsing, refused rather than read in part (digitize.py's writers emit plain decimal integers and float.hex() values; a CR of a
// CRLF line is removed first). Stricter than Python's int(), which also takes surrounding blanks and a leading +.
long long WholeInteger(const std::string& text, const std::string& what) {
  long long value = 0;
  const auto [end, error] = std::from_chars(text.data(), text.data() + text.size(), value);
  if (error != std::errc() || end != text.data() + text.size()) throw minijson::JsonError(what + " " + text + " is not an integer");
  return value;
}

unsigned long long WholeUnsigned(const std::string& text, const std::string& what) {
  unsigned long long value = 0;
  const auto [end, error] = std::from_chars(text.data(), text.data() + text.size(), value);
  if (error != std::errc() || end != text.data() + text.size()) throw minijson::JsonError(what + " " + text + " is not an unsigned 64-bit integer");
  return value;
}

double WholeNumber(const std::string& text, const std::string& what) {
  char* end = nullptr;
  const double value = std::strtod(text.c_str(), &end);
  if (text.empty() || *end != '\0' || !std::isfinite(value)) throw minijson::JsonError(what + " " + text + " is not a finite number");
  return value;
}

// A bin key of efficiencies or transit counts: canonical, str(int(k)) == k in Python ("0", or an optional minus and no leading zero), and
// within int64. Python looks efficiencies up by str(bin), so "01" is not bin 1 there; std::stoll would have read "01", "-0" and "1x".
long long BinKey(const std::string& key, const std::string& what) {
  const std::size_t digits = !key.empty() && key[0] == '-' ? 1 : 0;
  bool canonical = key.size() > digits && (key[digits] != '0' || (key.size() == 1));
  for (std::size_t at = digits; canonical && at < key.size(); ++at) canonical = key[at] >= '0' && key[at] <= '9';
  long long value = 0;
  const auto [end, error] = std::from_chars(key.data(), key.data() + key.size(), value);
  if (!canonical || error != std::errc() || end != key.data() + key.size())
    throw g4sim::StreamError("bin-key", what + " key \"" + key + "\" is not a canonical integer within int64");
  return value;
}

double Positive(const Value& node, const std::string& what) {
  const double value = node.number(what);
  if (!(value > 0) || !std::isfinite(value)) throw minijson::JsonError(what + " must be positive");
  return value;
}

g4sim::StreamKey KeyOf(const Value& pair, const std::string& where) {
  const auto& words = pair.array(where);
  if (words.size() != 2) throw minijson::JsonError(where + ": a key is two 32-bit words");
  for (const Value& word : words) {
    const double value = word.number(where);
    if (!(value >= 0 && value < 4294967296.0) || value != std::floor(value)) throw minijson::JsonError(where + ": a key word is an integer from 0 to 2^32 - 1");
  }
  return {static_cast<std::uint32_t>(words[0].num), static_cast<std::uint32_t>(words[1].num)};
}

// Python's integers do not overflow: an int64 sum that would is refused (C++ stricter, class (b) of WP1a item 5), never wrapped
long long CheckedSum(long long a, long long b, const std::string& what) {
  if ((b > 0 && a > INT64_MAX - b) || (b < 0 && a < INT64_MIN - b)) throw g4sim::StreamError("int64-range", what + " leaves int64");
  return a + b;
}

struct Job {
  std::string stageName;
  double lightYield = 0, resolutionScale = 0, yieldWidth = 0;
  std::size_t channels = 0;
  std::map<long long, std::vector<double>> efficiencies;
  bool timing = false, mapped = false;
  double decayNs = 0, riseNs = 0, transitNs = 0;
  std::vector<double> edges;
  std::map<long long, std::vector<long long>> transitCounts;
  double gain = 0, excessNoise = 0, darkRate = 0, gateNs = 0;
  double noiseSigma = 0, threshold = 0, lsb = 0;
  int bits = 0;
  g4sim::StreamKey stageKey, yieldKey, sensorKey, electronicsKey;
  std::vector<g4sim::StreamKey> timeKeys;
  bool marker = false;  // conditions_table: the job's conditions come in the side table of --conditions
  std::string markerId;
  double markerCells = 0, markerBytes = 0;
};

// digitize.check_job's refusal of a mean dark count that is too large to draw, with its text: a job started by hand has not passed it.
// It comes while the job is read, so before any draw and any output file, in every mode.
void CheckDarkCounts(double rate, double gate) {
  const double mean = rate * gate;
  if (!std::isfinite(rate) || !std::isfinite(gate) || !(mean > kPoissonMeanLimit)) return;
  char text[200];
  std::snprintf(text, sizeof text, "dark counts (dark_rate_per_ns x gate_ns): a Poisson mean of %.6g is above %.0e, the largest that is drawn: beyond it rounding spoils the sampler's acceptance test",
                mean, kPoissonMeanLimit);
  throw g4sim::StreamError("dark-counts", text);
}

Job ReadJob(const Value& j) {
  if (j.at("schema", "job").str != "g4sim-digi-job/1") throw minijson::JsonError("job: not a g4sim-digi-job/1");
  // D83 (9): a job that carries `conditions` is refused rather than digitized without them; the key counts even when it is null, as Python
  // tests `"conditions" in job`. event_time_ns alone is never read and stays accepted.
  // A raw snapshot is never read (Python resolves it into the side table, WP3 of task g4sim-digi): `conditions` is refused even when
  // null, and the canonical job carries the marker conditions_table instead.
  if (j.has("conditions")) throw minijson::JsonError("conditions: g4sim_digi reads conditions only through the side table (conditions_table and --conditions)");
  Job job;
  if (j.has("conditions_table")) {
    const Value& marker = j.obj.at("conditions_table");
    job.marker = true;
    job.markerId = marker.at("id", "conditions_table").string("conditions_table.id");
    bool hex = job.markerId.size() == 32;
    for (const char c : job.markerId) hex = hex && ((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'));
    if (!hex) throw minijson::JsonError("conditions_table.id: 32 lowercase hex digits");
    job.markerCells = marker.at("cells", "conditions_table").number("conditions_table.cells");
    job.markerBytes = marker.at("bytes", "conditions_table").number("conditions_table.bytes");
    for (const double count : {job.markerCells, job.markerBytes})
      if (!(count >= 0 && count <= 9007199254740992.0) || count != std::floor(count)) throw minijson::JsonError("conditions_table: cells and bytes are integers from 0 to 2^53");
  }
  const Value& stage = j.at("stage", "job");
  job.stageName = stage.at("name", "stage").str;
  job.lightYield = stage.at("light_yield_per_MeV", "stage").number("light_yield_per_MeV");
  job.resolutionScale = stage.at("resolution_scale", "stage").number("resolution_scale");
  if (stage.has("yield_relative_width")) job.yieldWidth = stage.obj.at("yield_relative_width").number("yield_relative_width");
  job.channels = j.at("channels", "job").array("channels").size();
  if (job.channels == 0) throw minijson::JsonError("channels: at least one");
  for (const auto& [bin, values] : j.at("efficiencies", "job").obj) {
    std::vector<double> row;
    for (const auto& value : values.array("efficiencies")) row.push_back(value.number("efficiency"));
    if (row.size() != job.channels) throw minijson::JsonError("efficiencies of bin " + bin + ": one per channel");
    job.efficiencies[BinKey(bin, "efficiencies")] = row;
  }
  if (j.has("timing") && j.obj.at("timing").isObject()) {
    const Value& timing = j.obj.at("timing");
    job.timing = true;
    job.decayNs = timing.at("decay_ns", "timing").number("decay_ns");
    if (timing.has("rise_ns")) job.riseNs = timing.obj.at("rise_ns").number("rise_ns");
    const Value& transit = timing.at("transit", "timing");
    const std::string kind = transit.at("kind", "transit").str;
    if (kind == "exponential") {
      job.transitNs = Positive(transit.at("transit_ns", "transit"), "transit_ns");
    } else if (kind == "mapped") {
      job.mapped = true;
      for (const auto& edge : transit.at("edges_ns", "transit").array("edges_ns")) job.edges.push_back(edge.number("edge"));
      for (const auto& [bin, counts] : transit.at("counts", "transit").obj) {
        std::vector<long long> row;
        for (const auto& count : counts.array("counts")) {
          const double value = count.number("count");
          if (value < 0 || value != std::floor(value)) throw minijson::JsonError("a transit count is a non-negative integer");
          // the JSON number is read as a double: above 2^53 it may not be the integer Python reads, and above 2^63 it has no int64
          if (value > 9007199254740992.0) throw g4sim::StreamError("int64-range", "a transit count above 2^53");
          row.push_back(static_cast<long long>(value));
        }
        // a valid map has one edge more than counts (efficiency_map.py); Python reads edges[at + 1] only for the cell it selects, and
        // raises when that runs past the edges, so a mismatched row is refused here, before any draw (C++ stricter, class (a))
        if (row.size() + 1 != job.edges.size())
          throw g4sim::StreamError("transit-edges", "bin " + bin + ": " + std::to_string(row.size()) + " transit counts need " + std::to_string(row.size() + 1) +
                                                        " edges, not " + std::to_string(job.edges.size()));
        job.transitCounts[BinKey(bin, "timing.transit.counts")] = row;
      }
    } else {
      throw minijson::JsonError("transit kind " + kind);
    }
  }
  const Value& sensor = j.at("sensor", "job");
  job.gain = sensor.at("gain", "sensor").number("gain");
  job.excessNoise = sensor.at("excess_noise", "sensor").number("excess_noise");
  job.darkRate = sensor.at("dark_rate_per_ns", "sensor").number("dark_rate_per_ns");
  job.gateNs = sensor.at("gate_ns", "sensor").number("gate_ns");
  CheckDarkCounts(job.darkRate, job.gateNs);
  const Value& electronics = j.at("electronics", "job");
  job.noiseSigma = electronics.at("noise_sigma", "electronics").number("noise_sigma");
  job.threshold = electronics.at("threshold", "electronics").number("threshold");
  job.lsb = Positive(electronics.at("lsb", "electronics"), "lsb");
  const double bits = electronics.at("bits", "electronics").number("bits");
  if (bits != std::floor(bits) || bits < 1 || bits > 62) throw minijson::JsonError("bits is an integer from 1 to 62");
  job.bits = static_cast<int>(bits);
  const Value& keys = j.at("keys", "job");
  job.stageKey = KeyOf(keys.at("stage", "keys"), "keys.stage");
  job.yieldKey = KeyOf(keys.at("yield", "keys"), "keys.yield");
  job.sensorKey = KeyOf(keys.at("sensor", "keys"), "keys.sensor");
  job.electronicsKey = KeyOf(keys.at("electronics", "keys"), "keys.electronics");
  for (const auto& pair : keys.at("time_blocks", "keys").array("time_blocks")) job.timeKeys.push_back(KeyOf(pair, "keys.time_blocks"));
  return job;
}

// response.photon_moments: the variance of a bin, resolution_scale ** 2 * light_yield * E^L + light_yield * E^S + n^L / 12
double BinVariance(const Job& job, const Bin& bin) {
  const double square = g4sim::PythonSquare(job.resolutionScale);
  // Python's float ** raises OverflowError when a finite base gives an infinite power: for every bin, before either branch
  if (std::isfinite(job.resolutionScale) && !std::isfinite(square)) throw g4sim::StreamError("square-range", "resolution_scale ** 2 overflows");
  return square * job.lightYield * bin.large + job.lightYield * bin.small + static_cast<double>(bin.steps) * kRoundingVariance;
}

// response.yield_factor's shape, 1.0 / relative_width ** 2, for a width that is not <= 0
double YieldShape(double width) {
  const double square = g4sim::PythonSquare(width);
  if (std::isfinite(width) && !std::isfinite(square)) throw g4sim::StreamError("square-range", "yield_relative_width ** 2 overflows");
  if (square == 0) throw g4sim::StreamError("square-range", "yield_relative_width ** 2 is zero (1.0 / 0 raises)");
  return 1.0 / square;
}

// response.bin_photons
long long BinPhotons(g4sim::SubStream& stream, const Job& job, const Bin& bin, double factor) {
  double mean = job.lightYield * (bin.large + bin.small);
  const double variance = BinVariance(job, bin);
  mean *= factor;
  if (mean <= kPoissonLimit) return stream.Poisson(mean);
  const double width = std::sqrt(std::max(variance * factor - kRoundingVariance, 0.0));
  const double drawn = std::floor(stream.Gaussian(mean, width) + 0.5);
  if (!std::isfinite(drawn)) throw g4sim::StreamError("photon-draw", "the Gaussian photon draw is not finite (math.floor raises)");
  if (drawn < 0) return 0;  // max(..., 0), applied before the cast
  if (drawn >= 0x1p63) throw g4sim::StreamError("int64-range", "a photon draw of 2^63 or more leaves int64 (Python keeps it exact)");
  return static_cast<long long>(drawn);
}

// efficiency_map.transit_ns's checks, made before its draw: the bin has a row, and the row a detected photon. Returns the row's total.
long long CheckedTransit(const Job& job, long long bin) {
  auto found = job.transitCounts.find(bin);
  if (found == job.transitCounts.end()) throw g4sim::StreamError("map-bin", "bin " + std::to_string(bin) + " has no arrival-time distribution");
  long long total = 0;
  for (long long count : found->second) total = CheckedSum(total, count, "a bin's transit counts");
  if (total == 0) throw g4sim::StreamError("map-transit", "bin " + std::to_string(bin) + " detected no photon");
  return total;
}

// efficiency_map.transit_ns
double MappedTransit(const Job& job, long long bin, double uniform) {
  const long long total = CheckedTransit(job, bin);
  const std::vector<long long>& row = job.transitCounts.at(bin);
  const double target = uniform * static_cast<double>(total);
  double running = 0.0;
  for (std::size_t at = 0; at < row.size(); ++at) {
    const long long count = row[at];
    if (count && running + static_cast<double>(count) >= target) return job.edges[at] + (target - running) / static_cast<double>(count) * (job.edges[at + 1] - job.edges[at]);
    running += static_cast<double>(count);
  }
  return job.edges.back();
}

// response.photon_times
std::vector<double> PhotonTimes(const Job& job, long long event, unsigned long long volume, long long bin, long long photons) {
  std::vector<double> times;
  times.reserve(static_cast<std::size_t>(photons));
  for (long long start = 0; start < photons; start += kPhotonBlock) {
    const std::size_t block = static_cast<std::size_t>(start / kPhotonBlock);
    if (block >= job.timeKeys.size()) throw g4sim::StreamError("time-blocks", "the job carries keys for " + std::to_string(job.timeKeys.size()) + " photon blocks");
    g4sim::SubStream stream(job.timeKeys[block], static_cast<std::uint64_t>(event), volume, static_cast<std::uint32_t>(bin));
    for (long long at = 0; at < std::min(kPhotonBlock, photons - start); ++at) {
      const auto g = stream.Group();
      const double delay = -job.decayNs * std::log(g[0]) - (job.riseNs > 0 ? job.riseNs * std::log(stream.Group()[0]) : 0.0);
      const double transit = job.mapped ? MappedTransit(job, bin, g[1]) : -job.transitNs * std::log(g[1]);
      times.push_back(delay + transit);
    }
  }
  return times;
}

// --- the run: the bins, the channel stage, and the three modes (digitization, and the two C++ steps of the quantile hybrid)

using Grouped = std::map<std::pair<long long, unsigned long long>, std::map<long long, Bin>>;

Job LoadJob(const std::string& jobPath) {
  std::ifstream jobFile(jobPath, std::ios::binary);
  if (!jobFile) throw minijson::JsonError("cannot read " + jobPath);
  std::stringstream text;
  text << jobFile.rdbuf();
  return ReadJob(minijson::parse(text.str()));
}

// BINS rows grouped by (event, volume), each with its bins: the order of the draws below (Python's sorted() of the same keys)
Grouped ReadBins(const std::string& binsPath, const Job& job) {
  Grouped grouped;
  std::set<std::tuple<long long, unsigned long long, long long>> seen;
  std::ifstream bins(binsPath);
  if (!bins) throw minijson::JsonError("cannot read " + binsPath);
  std::string line;
  while (std::getline(bins, line)) {
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line.empty()) continue;
    std::vector<std::string> fields;
    std::stringstream row(line);
    std::string field;
    while (std::getline(row, field, ',')) fields.push_back(field);
    if (fields.size() != 6) throw minijson::JsonError("a bins row has six fields: " + line);
    const long long event = WholeInteger(fields[0], "event");
    const unsigned long long volume = WholeUnsigned(fields[1], "volume");
    const long long bin = WholeInteger(fields[2], "bin");
    if (bin < 0 || bin >= (1LL << 16)) throw g4sim::StreamError("sub-index", "bin " + fields[2] + " needs more than 16 bits");
    if (volume > (UINT64_MAX - (job.channels - 1)) / job.channels) throw g4sim::StreamError("identity-range", "volume " + fields[1] + " times the channels leaves 64 bits");
    if (!seen.insert({event, volume, bin}).second) throw g4sim::StreamError("bin-twice", "event " + fields[0] + ", volume " + fields[1] + ": bin " + fields[2] + " appears twice");
    grouped[{event, volume}][bin] = {WholeNumber(fields[3], "E_large"), WholeNumber(fields[4], "E_small"), WholeInteger(fields[5], "n_large")};
  }
  return grouped;
}

// response.yield_factor: `if relative_width <= 0` is false for NaN, which goes on to Gamma(NaN) and fails there
double YieldFactor(const Job& job, long long event, unsigned long long volume) {
  if (job.yieldWidth <= 0) return 1.0;
  const double shape = YieldShape(job.yieldWidth);
  return g4sim::SubStream(job.yieldKey, static_cast<std::uint64_t>(event), volume).Gamma(shape) / shape;
}

// The conditions side table (--conditions TABLE, WP3 of task g4sim-digi). Python resolves the snapshot, so no time is parsed here:
//   line 1      the id of the job's conditions_table marker (32 hex digits)
//   e,E,S       event E reads the values of segment S (an IOV of the snapshot)
//   c,S,V,C,G,T,D  segment S, volume V, channel C: the gain (sensor gain x gain_factor) and the threshold as hex floats, dead 0 or 1
// The table must match the marker: its id, its count of c lines and its length in bytes. A cell or event the run needs and the table
// lacks is refused, never defaulted.
struct Cell {
  double gain = 0, threshold = 0;
  bool dead = false;
};

struct Conditions {
  std::map<long long, long long> segments;
  std::map<std::tuple<long long, unsigned long long, unsigned long long>, Cell> cells;

  const Cell& At(long long event, unsigned long long volume, unsigned long long channel) const {
    const auto segment = segments.find(event);
    if (segment == segments.end()) throw g4sim::StreamError("conditions-table", "event " + std::to_string(event) + " has no row in the conditions table");
    const auto cell = cells.find({segment->second, volume, channel});
    if (cell == cells.end())
      throw g4sim::StreamError("conditions-table", "segment " + std::to_string(segment->second) + ", volume " + std::to_string(volume) + ", channel " +
                                                     std::to_string(channel) + " has no row in the conditions table");
    return cell->second;
  }
};

std::unique_ptr<Conditions> ReadConditions(const Job& job, const std::string& tablePath) {
  if (!job.marker && tablePath.empty()) return nullptr;
  if (!job.marker) throw g4sim::StreamError("conditions-table", "--conditions names a table, but the job carries no conditions_table marker");
  if (tablePath.empty()) throw g4sim::StreamError("conditions-table", "the job carries a conditions_table marker: name its table with --conditions");
  std::ifstream file(tablePath, std::ios::binary);
  if (!file) throw g4sim::StreamError("conditions-table", "cannot read " + tablePath);
  std::stringstream buffer;
  buffer << file.rdbuf();
  const std::string text = buffer.str();
  if (static_cast<double>(text.size()) != job.markerBytes)
    throw g4sim::StreamError("conditions-table", "the table has " + std::to_string(text.size()) + " bytes, its marker says otherwise");
  if (text.empty() || text.back() != '\n') throw g4sim::StreamError("conditions-table", "the table does not end with a line feed");
  auto table = std::make_unique<Conditions>();
  std::size_t start = 0, lineNumber = 0;
  double cells = 0;
  while (start < text.size()) {
    const std::size_t stop = text.find('\n', start);
    const std::string line = text.substr(start, stop - start);
    start = stop + 1;
    if (lineNumber++ == 0) {
      if (line != job.markerId) throw g4sim::StreamError("conditions-table", "the table's id is not the marker's: a foreign table");
      continue;
    }
    std::vector<std::string> fields;
    std::size_t from = 0;
    while (true) {
      const std::size_t comma = line.find(',', from);
      fields.push_back(line.substr(from, comma == std::string::npos ? std::string::npos : comma - from));
      if (comma == std::string::npos) break;
      from = comma + 1;
    }
    if (fields[0] == "e" && fields.size() == 3) {
      const long long segment = WholeInteger(fields[2], "segment");
      if (segment < 0 || !table->segments.emplace(WholeInteger(fields[1], "event"), segment).second)
        throw g4sim::StreamError("conditions-table", "event row " + line + ": a second row or a negative segment");
    } else if (fields[0] == "c" && fields.size() == 7) {
      const long long segment = WholeInteger(fields[1], "segment");
      const unsigned long long volume = WholeUnsigned(fields[2], "volume"), channel = WholeUnsigned(fields[3], "channel");
      if (fields[6] != "0" && fields[6] != "1") throw g4sim::StreamError("conditions-table", "cell row " + line + ": dead is 0 or 1");
      const Cell cell{WholeNumber(fields[4], "gain"), WholeNumber(fields[5], "threshold"), fields[6] == "1"};
      if (segment < 0 || !table->cells.emplace(std::make_tuple(segment, volume, channel), cell).second)
        throw g4sim::StreamError("conditions-table", "cell row " + line + ": a second row or a negative segment");
      cells += 1;
    } else {
      throw g4sim::StreamError("conditions-table", "a table row is e,EVENT,SEGMENT or c,SEGMENT,VOLUME,CHANNEL,GAIN,THRESHOLD,DEAD: " + line);
    }
  }
  if (cells != job.markerCells) throw g4sim::StreamError("conditions-table", "the table has " + std::to_string(static_cast<long long>(cells)) + " cells, its marker says otherwise");
  return table;
}

// response.sensor_response and response.electronics_response per channel of one (event, volume), cell = volume x channels + channel, on
// the channel streams; with conditions the cell's gain and threshold, and a dead channel's code None (-1) after the electronics, which
// still run and still fail as in Python (digitize.py: every draw made, every error raised)
void ChannelRows(const Job& job, const Conditions* conditions, long long event, unsigned long long volume, const long long* photoelectrons, RowWriter& channels) {
  for (std::size_t at = 0; at < job.channels; ++at) {
    const Cell* cell = conditions ? &conditions->At(event, volume, at) : nullptr;
    const double gain = cell ? cell->gain : job.gain, threshold = cell ? cell->threshold : job.threshold;
    const unsigned long long identity = volume * job.channels + at;
    g4sim::SubStream sensor(job.sensorKey, static_cast<std::uint64_t>(event), identity);
    const long long total = CheckedSum(photoelectrons[at], sensor.Poisson(job.darkRate * job.gateNs), "photoelectrons plus dark counts");
    // with conditions the gain may be an int in Python, which forms total * gain exactly and rounds once; C++ rounds twice above 2^53
    // (class (b)); the side table does not carry the int type, so this holds for every conditions job
    if (cell && total > (1LL << 53)) throw g4sim::StreamError("int64-range", "photoelectrons plus dark counts above 2^53 in a conditions job (Python may keep total * gain exact)");
    const double charge = total ? std::max(sensor.Gaussian(static_cast<double>(total) * gain, job.excessNoise * gain * std::sqrt(static_cast<double>(total))), 0.0) : 0.0;
    g4sim::SubStream electronics(job.electronicsKey, static_cast<std::uint64_t>(event), identity);
    const double signal = electronics.Gaussian(charge, job.noiseSigma);  // response.electronics_response
    if (std::isnan(signal)) throw g4sim::StreamError("signal-nan", "a NaN signal: check gain, noise and the bins' energies");  // Python's int(nan) raises
    const long long top = (1LL << job.bits) - 1;  // bits <= 62
    const double scaled = signal / job.lsb;  // int() truncates toward zero, and min() caps it: clamped in double before the cast
    long long code = -1;
    if (!(signal < threshold)) {
      // int() raises on +-inf, including a finite signal over a subnormal lsb; a signal below the threshold is never scaled (None)
      if (!std::isfinite(scaled)) throw g4sim::StreamError("signal-range", "signal / lsb is not finite at or above the threshold (int() raises)");
      if (scaled < -0x1p63) throw g4sim::StreamError("int64-range", "a code below -2^63 leaves int64 (Python keeps it exact)");
      code = scaled >= static_cast<double>(top) ? top : static_cast<long long>(scaled);
    }
    if (cell && cell->dead) code = -1;  // a dead channel keeps its photoelectrons and charge; only its code is None
    channels.Int(event).Unsigned(volume).Unsigned(at).Int(photoelectrons[at]).Bits(charge).Int(code).End();
  }
}

int Run(const std::string& jobPath, const std::string& binsPath, const std::string& channelsPath, const std::string& timesPath, bool noTimes,
        const std::string& tablePath) {
  const Job job = LoadJob(jobPath);
  if (job.timing && !noTimes && timesPath.empty()) throw minijson::JsonError("timing is on: name the times file, or pass --no-times");
  const std::unique_ptr<Conditions> conditions = ReadConditions(job, tablePath);
  const Grouped grouped = ReadBins(binsPath, job);
  RowWriter channels(channelsPath);
  std::unique_ptr<RowWriter> times(job.timing && !noTimes ? new RowWriter(timesPath) : nullptr);
  for (const auto& [where, binRows] : grouped) {
    const auto& [event, volume] = where;
    const double factor = YieldFactor(job, event, volume);
    std::vector<long long> photoelectrons(job.channels, 0);
    for (const auto& [binIndex, bin] : binRows) {
      auto efficiencies = job.efficiencies.find(binIndex);
      if (efficiencies == job.efficiencies.end()) throw g4sim::StreamError("efficiencies", "bin " + std::to_string(binIndex) + " has no efficiencies");
      g4sim::SubStream stream(job.stageKey, static_cast<std::uint64_t>(event), volume, static_cast<std::uint32_t>(binIndex));
      const long long photons = BinPhotons(stream, job, bin, factor);
      std::vector<long long> counts = stream.Multinomial(photons, efficiencies->second);
      counts.resize(job.channels);
      long long detected = 0;
      for (std::size_t at = 0; at < job.channels; ++at) photoelectrons[at] = CheckedSum(photoelectrons[at], counts[at], "a channel's photoelectrons"), detected += counts[at];
      if (job.timing && detected && noTimes) {
        if (job.mapped) CheckedTransit(job, binIndex);  // Python calls photon_times only if timing and sum(counts)
      } else if (job.timing && detected) {
        const std::vector<double> drawn = PhotonTimes(job, event, volume, binIndex, detected);
        std::size_t start = 0;
        for (std::size_t at = 0; at < job.channels; ++at)
          for (long long k = 0; k < counts[at]; ++k) times->Int(event).Unsigned(volume).Int(binIndex).Unsigned(at).Bits(drawn[start++]).End();
      }
    }
    ChannelRows(job, conditions.get(), event, volume, photoelectrons.data(), channels);
  }
  channels.Close();
  if (times) times->Close();
  return 0;
}

// The quantile hybrid (coupling quantile, WP1b of task g4sim-digi) exchanges binary files: int64 and float64, little-endian. A host of
// another byte order refuses both modes, so the adapter's self-check fails there.
bool LittleEndian() {
  const std::uint16_t one = 1;
  unsigned char first = 0;
  std::memcpy(&first, &one, 1);
  return first == 1;
}

void CheckHybrid(const Job& job) {
  static_assert(sizeof(double) == 8 && sizeof(long long) == 8 && std::numeric_limits<double>::is_iec559, "the exchange is IEEE 754 float64 and int64");
  if (!LittleEndian()) throw g4sim::StreamError("byte-order", "the quantile hybrid exchanges little-endian files: this host is not little-endian");
  // coupled_digitize refuses a job with timing (evaluator.coupling_timing): the quantile coupling draws no photon times
  if (job.timing) throw g4sim::StreamError("coupling-timing", "the quantile coupling draws no photon times: a job with timing is refused");
}

template <typename T>
void WriteBinary(const std::string& path, const std::vector<T>& values) {
  std::FILE* out = std::fopen(path.c_str(), "wb");
  if (!out) throw std::runtime_error("cannot write " + path);
  const bool written = values.empty() || std::fwrite(values.data(), sizeof(T), values.size(), out) == values.size();
  const bool failed = std::ferror(out) != 0;
  if (std::fclose(out) != 0 || !written || failed) throw std::runtime_error("writing " + path + " failed");
}

// Mode 1, --quantile-draws JOB BINS HEADER_OUT PHOTONS_OUT UNIFORMS_OUT: per (event, volume) the yield factor; per bin, on the volume stream
// of the stage at sub-index bin, N_b (response.bin_photons) and then one output group per channel whose first variate is the channel's
// uniform, for every bin, N_b = 0 included: coupled_digitize's draws. PHOTONS_OUT holds N_b as int64 per (event, volume, bin), UNIFORMS_OUT
// the uniforms as float64 per (event, volume, bin, channel), in that order (Python's sorted order); HEADER_OUT, written last, the counts.
int QuantileDraws(const std::string& jobPath, const std::string& binsPath, const std::string& headerPath, const std::string& photonsPath,
                  const std::string& uniformsPath, const std::string& tablePath) {
  const Job job = LoadJob(jobPath);
  CheckHybrid(job);
  ReadConditions(job, tablePath);  // the marker and its table are checked here too; mode 2 applies them
  const Grouped grouped = ReadBins(binsPath, job);
  std::vector<long long> photons;
  std::vector<double> uniforms;
  for (const auto& [where, binRows] : grouped) {
    const auto& [event, volume] = where;
    const double factor = YieldFactor(job, event, volume);
    for (const auto& [binIndex, bin] : binRows) {
      if (job.efficiencies.find(binIndex) == job.efficiencies.end()) throw g4sim::StreamError("efficiencies", "bin " + std::to_string(binIndex) + " has no efficiencies");
      g4sim::SubStream stream(job.stageKey, static_cast<std::uint64_t>(event), volume, static_cast<std::uint32_t>(binIndex));
      photons.push_back(BinPhotons(stream, job, bin, factor));
      for (std::size_t at = 0; at < job.channels; ++at) uniforms.push_back(stream.Group()[0]);
    }
  }
  WriteBinary(photonsPath, photons);
  WriteBinary(uniformsPath, uniforms);
  std::ofstream header(headerPath, std::ios::binary);
  header << "{\"schema\": \"g4sim-digi-quantile-draws/1\", \"order\": [\"event\", \"volume\", \"bin\", \"channel\"], \"bins\": " << photons.size()
         << ", \"channels\": " << job.channels << ", \"photons_bytes\": " << photons.size() * sizeof(long long)
         << ", \"uniforms_bytes\": " << uniforms.size() * sizeof(double) << "}\n";
  header.close();
  if (!header) throw std::runtime_error("writing " + headerPath + " failed");
  return 0;
}

// Mode 2, --quantile-channels JOB BINS PE_HEADER PE_IN CHANNELS_OUT: the per-channel photoelectrons Python's quantile step gives (int64
// per (event, volume, channel), in that order; PE_HEADER {"schema": "g4sim-digi-quantile-pe/1", "pairs", "channels", "bytes"}) go through
// the sensor and the electronics on g4sim's channel streams, with the conditions of the side table, as ChannelRows does for the
// digitization.
int QuantileChannels(const std::string& jobPath, const std::string& binsPath, const std::string& headerPath, const std::string& pePath,
                     const std::string& channelsPath, const std::string& tablePath) {
  const Job job = LoadJob(jobPath);
  CheckHybrid(job);
  const std::unique_ptr<Conditions> conditions = ReadConditions(job, tablePath);
  const Grouped grouped = ReadBins(binsPath, job);
  std::ifstream headerFile(headerPath, std::ios::binary);
  if (!headerFile) throw minijson::JsonError("cannot read " + headerPath);
  std::stringstream headerText;
  headerText << headerFile.rdbuf();
  const Value header = minijson::parse(headerText.str());
  if (header.at("schema", "pe header").string("pe header schema") != "g4sim-digi-quantile-pe/1") throw minijson::JsonError("pe header: not a g4sim-digi-quantile-pe/1");
  const double pairs = header.at("pairs", "pe header").number("pairs"), channels = header.at("channels", "pe header").number("channels");
  const double bytes = header.at("bytes", "pe header").number("bytes");
  const std::size_t want = grouped.size() * job.channels;
  if (pairs != static_cast<double>(grouped.size()) || channels != static_cast<double>(job.channels) || bytes != static_cast<double>(want * sizeof(long long)))
    throw g4sim::StreamError("exchange", "the photoelectron header does not match the job and its bins");
  std::ifstream peFile(pePath, std::ios::binary);
  if (!peFile) throw minijson::JsonError("cannot read " + pePath);
  std::stringstream peBuffer;
  peBuffer << peFile.rdbuf();
  const std::string peBytes = peBuffer.str();
  if (peBytes.size() != want * sizeof(long long)) throw g4sim::StreamError("exchange", "the photoelectron file has " + std::to_string(peBytes.size()) + " bytes, not " + std::to_string(want * sizeof(long long)));
  std::vector<long long> photoelectrons(want);
  if (want) std::memcpy(photoelectrons.data(), peBytes.data(), peBytes.size());
  for (const long long value : photoelectrons)
    if (value < 0) throw g4sim::StreamError("exchange", "a negative photoelectron count");
  RowWriter out(channelsPath);
  std::size_t pair = 0;
  for (const auto& [where, binRows] : grouped) {
    ChannelRows(job, conditions.get(), where.first, where.second, photoelectrons.data() + pair * job.channels, out);
    ++pair;
  }
  out.Close();
  return 0;
}

}  // namespace

// --uniforms KEY0 KEY1 EVENT IDENTITY SUB N: the first N output groups of one sub-stream, two variates per line as %a (gate 2, level 1)
// A decimal argument of --uniforms: digits only, no leading zero, at most `limit`. std::stoul read " 1", "+1", "-1" (wrapped), "1x"
// and narrowed past 2^32 to uint32 without a check (C++ review g4sim-digi-cxx-r2, suggested obligation).
std::uint64_t UniformsArgument(const std::string& text, std::uint64_t limit, const std::string& what) {
  bool canonical = !text.empty() && (text[0] != '0' || text.size() == 1);
  for (const char c : text) canonical = canonical && c >= '0' && c <= '9';
  std::uint64_t value = 0;
  const auto [end, error] = std::from_chars(text.data(), text.data() + text.size(), value);
  if (!canonical || error != std::errc() || end != text.data() + text.size() || value > limit)
    throw g4sim::StreamError("uniforms-argument", what + " \"" + text + "\" is not a decimal integer in [0, " + std::to_string(limit) + "]");
  return value;
}

int Uniforms(char** argv) {
  constexpr std::uint64_t kWord = 0xFFFFFFFFull;
  g4sim::SubStream stream({static_cast<std::uint32_t>(UniformsArgument(argv[2], kWord, "KEY0")), static_cast<std::uint32_t>(UniformsArgument(argv[3], kWord, "KEY1"))},
                          UniformsArgument(argv[4], UINT64_MAX, "EVENT"), UniformsArgument(argv[5], UINT64_MAX, "IDENTITY"),
                          static_cast<std::uint32_t>(UniformsArgument(argv[6], kWord, "SUB")));
  for (long long at = 0, n = static_cast<long long>(UniformsArgument(argv[7], INT64_MAX, "N")); at < n; ++at) {
    const auto g = stream.Group();
    std::printf("%a,%a\n", g[0], g[1]);
  }
  return 0;
}

// --source-sha256: {"source_sha256": ..., "compiler": ..., "compiler_version": ..., "fp_contract": ...}
std::string JsonText(const std::string& text) {
  std::string out = "\"";
  for (const char c : text) {
    if (c == '"' || c == '\\') {
      out += '\\';
      out += c;
    } else if (static_cast<unsigned char>(c) < 0x20) {
      char escaped[8];
      std::snprintf(escaped, sizeof escaped, "\\u%04x", static_cast<unsigned>(static_cast<unsigned char>(c)));
      out += escaped;
    } else {
      out += c;
    }
  }
  return out + "\"";
}

int SourceIdentity() {
#if defined(__clang__)
  const std::string compiler = "clang";
#elif defined(__GNUC__)
  const std::string compiler = "gcc";
#else
  const std::string compiler = "unknown";
#endif
#ifdef __VERSION__
  const std::string version = __VERSION__;
#else
  const std::string version = "unknown";
#endif
  std::printf("{\"source_sha256\": %s, \"compiler\": %s, \"compiler_version\": %s, \"fp_contract\": %s}\n", JsonText(G4SIM_DIGI_SOURCE_SHA256).c_str(),
              JsonText(compiler).c_str(), JsonText(version).c_str(), JsonText(G4SIM_DIGI_STRING(G4SIM_DIGI_FP_CONTRACT)).c_str());
  return 0;
}

#ifdef G4SIM_DIGI_TEST_HOOKS
// Test-only build (G4SIM_DIGI_TEST_HOOKS, never set by CMake). --test-poisson MEAN U V [U V ...]: one Poisson draw whose output groups
// are the given pairs (hex floats), its count printed; the tests give rng._poisson_ptrs the same pairs through a stub stream.
int TestPoisson(int argc, char** argv) {
  std::vector<std::array<double, 2>> groups;
  for (int at = 3; at + 1 < argc; at += 2) groups.push_back({WholeNumber(argv[at], "u"), WholeNumber(argv[at + 1], "v")});
  g4sim::SubStream stream({0, 0}, 0, 0);
  stream.Inject(groups);
  std::printf("%lld\n", stream.Poisson(WholeNumber(argv[2], "mean")));
  return 0;
}

// --test-binomial TRIALS PROBABILITY U V [U V ...]: one binomial draw on the given output groups, as --test-poisson.
int TestBinomial(int argc, char** argv) {
  std::vector<std::array<double, 2>> groups;
  for (int at = 4; at + 1 < argc; at += 2) groups.push_back({WholeNumber(argv[at], "u"), WholeNumber(argv[at + 1], "v")});
  g4sim::SubStream stream({0, 0}, 0, 0);
  stream.Inject(groups);
  std::printf("%lld\n", stream.Binomial(WholeInteger(argv[2], "trials"), WholeNumber(argv[3], "probability")));
  return 0;
}

// --test-moments: lines "resolution_scale light_yield E_large E_small n_large width" (hex floats, n an integer) on standard input;
// per line the bits of the bin variance and of the yield shape, as the digitization computes them, so the squares can be compared
// with Python's x ** 2 bit for bit.
int TestMoments() {
  std::string line;
  while (std::getline(std::cin, line)) {
    std::istringstream words(line);
    std::string scale, yield, large, small, steps, width;
    if (!(words >> scale >> yield >> large >> small >> steps >> width)) throw minijson::JsonError("a moments line has six fields: " + line);
    Job job;
    job.resolutionScale = WholeNumber(scale, "resolution_scale");
    job.lightYield = WholeNumber(yield, "light_yield");
    const Bin bin{WholeNumber(large, "E_large"), WholeNumber(small, "E_small"), WholeInteger(steps, "n_large")};
    std::uint64_t variance, shape;
    const double values[2] = {BinVariance(job, bin), YieldShape(WholeNumber(width, "width"))};
    std::memcpy(&variance, &values[0], sizeof variance);
    std::memcpy(&shape, &values[1], sizeof shape);
    std::printf("%016llx %016llx\n", static_cast<unsigned long long>(variance), static_cast<unsigned long long>(shape));
  }
  return 0;
}
#endif

int main(int argc, char** argv) {
  if (argc == 2 && std::string(argv[1]) == "--source-sha256") return SourceIdentity();
#ifdef G4SIM_DIGI_TEST_HOOKS
  const bool binomial = argc >= 6 && argc % 2 == 0 && std::string(argv[1]) == "--test-binomial";
  if (binomial || (argc >= 5 && argc % 2 == 1 && std::string(argv[1]) == "--test-poisson") || (argc == 2 && std::string(argv[1]) == "--test-moments")) {
    try {
      return binomial ? TestBinomial(argc, argv) : argc == 2 ? TestMoments() : TestPoisson(argc, argv);
    } catch (const std::exception& err) {
      std::cerr << "g4sim_digi: " << err.what() << std::endl;
      return 2;
    }
  }
#endif
  if (argc == 8 && std::string(argv[1]) == "--uniforms") {
    try {
      return Uniforms(argv);
    } catch (const std::exception& err) {
      std::cerr << "g4sim_digi: " << err.what() << std::endl;
      return 2;
    }
  }
  // the digitization: [--no-times] [--conditions TABLE] JOB BINS CHANNELS_OUT [TIMES_OUT]; the quantile hybrid: --quantile-draws or
  // --quantile-channels, [--conditions TABLE] and five files. Options come first.
  std::string mode;
  bool noTimes = false;
  std::string table;
  int at = 1;
  for (; at < argc && std::string(argv[at]).rfind("--", 0) == 0; ++at) {
    const std::string option = argv[at];
    if (option == "--no-times" && !noTimes) {
      noTimes = true;
    } else if (option == "--conditions" && table.empty() && at + 1 < argc && std::string(argv[at + 1]).size()) {
      table = argv[++at];
    } else if ((option == "--quantile-draws" || option == "--quantile-channels") && mode.empty()) {
      mode = option;
    } else {
      mode = "usage";
      break;
    }
  }
  const std::vector<std::string> files(argv + at, argv + argc);
  const bool usable = mode.empty() ? (noTimes ? files.size() == 3 : files.size() == 3 || files.size() == 4) : mode != "usage" && !noTimes && files.size() == 5;
  if (!usable) {
    std::cerr << "usage: g4sim_digi [--no-times] [--conditions TABLE] JOB BINS CHANNELS_OUT [TIMES_OUT]   or   g4sim_digi --quantile-draws "
                 "[--conditions TABLE] JOB BINS HEADER_OUT PHOTONS_OUT UNIFORMS_OUT   or   g4sim_digi --quantile-channels [--conditions TABLE] JOB BINS "
                 "PE_HEADER PE_IN CHANNELS_OUT"
              << std::endl;
    return 2;
  }
  try {
    if (mode == "--quantile-draws") return QuantileDraws(files[0], files[1], files[2], files[3], files[4], table);
    if (mode == "--quantile-channels") return QuantileChannels(files[0], files[1], files[2], files[3], files[4], table);
    return Run(files[0], files[1], files[2], files.size() == 4 ? files[3] : "", noTimes, table);
  } catch (const std::exception& err) {
    std::cerr << "g4sim_digi: " << err.what() << std::endl;
    return 2;
  }
}
