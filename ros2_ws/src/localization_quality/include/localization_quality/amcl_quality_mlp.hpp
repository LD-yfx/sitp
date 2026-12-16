#pragma once

#include <opencv2/core.hpp>
#include <cmath>
#include <stdexcept>
#include <string>
#include <vector>

namespace localization_quality
{
// Sensor-derived navigation quality, calibrated OFFLINE against AMCL error.
// This network estimates neither pose nor visual/laser localization weights.
class AmclQualityMlp
{
public:
  void load(const std::string & path)
  {
    cv::FileStorage file(path, cv::FileStorage::READ);
    std::string kind, target, features;
    file["model_type"] >> kind;
    file["target"] >> target;
    file["features"] >> features;
    if (!file.isOpened() || kind != "amcl_quality_mlp_v1" ||
      target != "independent_amcl_pose_error" ||
      features != "q_laser,q_visual,illumination_quality,geometry_complexity,openness")
    {
      throw std::invalid_argument("AMCL calibration model schema/target mismatch");
    }
    file["mean"] >> mean_;
    file["scale"] >> scale_;
    file["weight1"] >> w1_;
    file["bias1"] >> b1_;
    file["weight2"] >> w2_;
    file["bias2"] >> b2_;
    check(mean_, 1, 5); check(scale_, 1, 5);
    check(w1_, 8, 5); check(b1_, 8, 1);
    check(w2_, 1, 8); check(b2_, 1, 1);
    for (int i = 0; i < 5; ++i) {
      if (scale_.at<double>(0, i) <= 0.0) {
        throw std::invalid_argument("AMCL calibration scale must be positive");
      }
    }
    loaded_ = true;
  }

  bool loaded() const {return loaded_;}

  double predict(const std::vector<double> & features) const
  {
    if (!loaded_ || features.size() != 5) {
      throw std::invalid_argument("AMCL calibration model unavailable/input mismatch");
    }
    cv::Mat x(5, 1, CV_64F);
    for (int i = 0; i < 5; ++i) {
      if (!std::isfinite(features[i])) {
        throw std::invalid_argument("nonfinite AMCL calibration input");
      }
      x.at<double>(i, 0) = (features[i] - mean_.at<double>(0, i)) / scale_.at<double>(0, i);
    }
    cv::Mat hidden = w1_ * x + b1_;
    cv::max(hidden, 0., hidden);
    const cv::Mat output = w2_ * hidden + b2_;
    const double logit = output.at<double>(0, 0);
    if (!std::isfinite(logit)) {
      throw std::invalid_argument("nonfinite AMCL calibration output");
    }
    return 1. / (1. + std::exp(-std::max(-40., std::min(40., logit))));
  }

private:
  static void check(const cv::Mat & value, int rows, int cols)
  {
    if (value.rows != rows || value.cols != cols || value.type() != CV_64F ||
      !cv::checkRange(value, true, nullptr))
    {
      throw std::invalid_argument("AMCL calibration matrix shape/type/value mismatch");
    }
  }
  bool loaded_ = false;
  cv::Mat mean_, scale_, w1_, b1_, w2_, b2_;
};
}  // namespace localization_quality
