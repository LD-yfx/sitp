#include "localization_quality/quality_core.hpp"
#include <gtest/gtest.h>
#include <cmath>
#include <cstdio>
#include <unistd.h>

namespace lq = localization_quality;

// An explicit numeric unit fixture; never exported as a trained simulation model.
static std::string fixture_model()
{
  const std::string path = "/tmp/sitp_mlp_unit_" + std::to_string(getpid()) + ".yaml";
  cv::FileStorage f(path, cv::FileStorage::WRITE);
  f << "model_type" << "amcl_quality_mlp_v1";
  f << "target" << "independent_amcl_pose_error";
  f << "features" << "q_laser,q_visual,illumination_quality,geometry_complexity,openness";
  f << "mean" << cv::Mat::zeros(1, 5, CV_64F);
  f << "scale" << cv::Mat::ones(1, 5, CV_64F);
  cv::Mat w1 = cv::Mat::zeros(8, 5, CV_64F); w1.at<double>(0, 0) = 1.;
  f << "weight1" << w1;
  f << "bias1" << cv::Mat::zeros(8, 1, CV_64F);
  cv::Mat w2 = cv::Mat::zeros(1, 8, CV_64F); w2.at<double>(0, 0) = 2.;
  f << "weight2" << w2;
  f << "bias2" << cv::Mat::zeros(1, 1, CV_64F);
  return path;
}

TEST(AmclQualityMlp, KnownNumericInferenceAndInvalidInputs)
{
  const auto path = fixture_model(); lq::AmclQualityMlp model; model.load(path);
  EXPECT_NEAR(model.predict({.4, .8, .2, .3, .4}), 1./(1.+std::exp(-.8)), 1e-12);
  EXPECT_THROW(model.predict({.4}), std::invalid_argument);
  EXPECT_THROW(model.predict({NAN, 0., 0., 0., 0.}), std::invalid_argument);
  std::remove(path.c_str());
}

TEST(AmclQualityMlp, VisualDegradationIsNotAnAmclFailureOverride)
{
  const auto path = fixture_model(); lq::QualityConfig c;
  c.fusion_strategy = "amcl_mlp"; c.context_model_path = path;
  lq::AdaptiveFusion fusion(c); EXPECT_TRUE(fusion.model_loaded());
  lq::LaserQuality laser; laser.valid = true; laser.quality = .8;
  lq::VisualQuality visual; visual.valid = true; visual.quality = .01;
  auto q = fusion.update(laser, visual);
  EXPECT_EQ(q.strategy, "amcl_mlp"); EXPECT_TRUE(q.visual_degraded);
  EXPECT_NEAR(q.q_fused, 1./(1.+std::exp(-1.6)), 1e-12);
  laser.valid = false; q = fusion.update(laser, visual);
  EXPECT_DOUBLE_EQ(q.q_fused, 0.); EXPECT_EQ(q.strategy, "amcl_mlp_laser_invalid");
  std::remove(path.c_str());
}

TEST(AmclQualityMlp, MissingModelFailsInsteadOfUsingHistoricalProxy)
{
  lq::QualityConfig c; c.fusion_strategy = "amcl_mlp";
  EXPECT_THROW(lq::AdaptiveFusion fusion(c), std::invalid_argument);
}
