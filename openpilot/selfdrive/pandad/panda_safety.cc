#include "selfdrive/pandad/pandad.h"

// No fingerprint queries, OBD multiplexing or CP-selected vehicle mode.
void PandaSafety::configureSafetyMode(bool) {
  panda_->set_safety_model(cereal::CarParams::SafetyModel::SILENT);
}
