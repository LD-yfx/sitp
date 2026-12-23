#include "localization_quality/causal_sync.hpp"
#include <functional>

#include <gtest/gtest.h>

namespace lq = localization_quality;

TEST(CausalSync, NeverUsesFutureSamplesAndBoundsQueue)
{
  lq::CausalQueue<int> queue(3);
  queue.push(1.0, 10);
  queue.push(3.0, 30);
  queue.push(2.0, 20);
  int value = 0;
  double delta = 0.0;
  ASSERT_TRUE(queue.match(2.5, 1.0, &value, &delta));
  EXPECT_EQ(value, 20);
  EXPECT_DOUBLE_EQ(delta, 0.5);
  queue.push(4.0, 40);
  EXPECT_EQ(queue.size(), 3U);
  EXPECT_EQ(queue.statistics().queue_drops, 1U);
  EXPECT_FALSE(queue.match(1.5, 1.0, &value, &delta));
  EXPECT_STREQ(lq::CausalQueue<int>::direction(), "causal_past");
}

TEST(CausalSync, DeferredFrameOnlyExecutesLatestEligibleJob)
{
  lq::CausalQueue<std::function<void()>> queue(4);
  int selected = 0;
  for (int t : {1, 3, 2}) {
    queue.push(t, [t, &selected]() {selected = t;});
  }
  std::function<void()> job;
  double delta;
  ASSERT_TRUE(queue.match(2.25, 0.25, &job, &delta));
  job();
  EXPECT_EQ(selected, 2);
  EXPECT_FALSE(queue.match(2.26, 0.25, &job, &delta));
  queue.clear();
  EXPECT_FALSE(queue.match(3, 0.25, &job, &delta));
}
