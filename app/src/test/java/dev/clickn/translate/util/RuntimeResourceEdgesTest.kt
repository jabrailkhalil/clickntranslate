package dev.clickn.translate.util

import java.math.BigInteger
import org.junit.Assert.*
import org.junit.Test

class RuntimeResourceEdgesTest {
    @Test fun thresholdIsExactEvenForLargeValidDurations() {
        val sizes = listOf(5L, 102L, 100_000_007L, 4_000_000_000_000_000_000L, Long.MAX_VALUE / 2, Long.MAX_VALUE)
        for (median in sizes) {
            val threshold = BigInteger.valueOf(median).multiply(BigInteger.valueOf(9)).add(BigInteger.valueOf(4)).divide(BigInteger.valueOf(5))
            val max = BigInteger.valueOf(Long.MAX_VALUE)
            for (sample in listOf(threshold.min(max), (threshold - BigInteger.ONE).min(max), max)) {
                val decision = RuntimePerformanceAnomalyPolicy.evaluate(List(3) { median }, sample.toLong(), 0)
                assertEquals("median=$median duration=$sample", sample >= threshold, decision.anomalous)
            }
        }
    }

    @Test fun samplingRoundsMemoryWithoutOverflowAndProratesIrregularCpuIntervals() {
        val time = longArrayOf(100, 1200, 1300, 3100)
        val cpu = longArrayOf(5, 2205, 2405, 3305)
        var i = 0
        val sampler = RuntimeResourceSampler({ time[i] }, { cpu[i] }, { Long.MAX_VALUE })
        for (index in time.indices) {
            i = index
            val sample = sampler.sample()
            assertEquals(Int.MAX_VALUE, sample.memoryMb)
            if (i == 3) assertEquals(0.65f, requireNotNull(sample.cpuCoreUsage), 0.00001f)
        }
        sampler.reset()
        assertNull(sampler.sample().cpuCoreUsage)
    }
}
