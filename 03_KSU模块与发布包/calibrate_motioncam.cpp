#include <fstream>
#include <iostream>
#include <stdexcept>

#include <nlohmann/json.hpp>

int main(int argc, char** argv) {
    if (argc != 3) {
        std::cerr << "Usage: calibrate-motioncam profile.json calibrated.json\n";
        return 2;
    }
    try {
        std::ifstream input(argv[1]);
        if (!input) throw std::runtime_error("Cannot open MotionCam profile");
        auto profile = nlohmann::json::parse(input);
        if (profile.at("cameraGroupId") != "back_24mm" ||
            profile.at("cameraId") != "0" ||
            !profile.at("blackWhiteLevels").is_object()) {
            throw std::runtime_error("Unexpected MotionCam 24mm profile schema");
        }
        auto& levels = profile.at("blackWhiteLevels");
        levels["customBlackLevel"] = {64.0, 64.0, 64.0, 64.0};
        levels["customWhiteLevel"] = 15408.0;
        levels["mode"] = "CUSTOM";
        std::ofstream output(argv[2], std::ios::binary | std::ios::trunc);
        output << profile.dump(2) << '\n';
        output.close();
        if (!output) throw std::runtime_error("Cannot save calibrated profile");
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}

