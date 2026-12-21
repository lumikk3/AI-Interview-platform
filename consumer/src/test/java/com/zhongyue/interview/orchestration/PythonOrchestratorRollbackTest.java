package com.zhongyue.interview.orchestration;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.runner.ApplicationContextRunner;

import static org.assertj.core.api.Assertions.assertThat;

/** PRACTICE_ORCHESTRATOR_ENABLED=false 时必须回到原 Spring AI provider 路径。 */
class PythonOrchestratorRollbackTest {

    private final ApplicationContextRunner contextRunner =
            new ApplicationContextRunner().withUserConfiguration(PythonOrchestratorAdapter.class);

    @Test
    void pythonAdapterIsAbsentWhenOrchestratorSwitchIsOff() {
        contextRunner
                .withPropertyValues("practice.orchestrator.enabled=false")
                .run(context -> assertThat(context).doesNotHaveBean(PythonOrchestratorAdapter.class));
    }
}
