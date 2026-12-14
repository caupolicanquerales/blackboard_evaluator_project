package com.capo.ast_weaver_java.services.weave;

import com.capo.ast_weaver_java.records.CoderChangesPayload;
import com.capo.ast_weaver_java.services.JavaASTWeaver;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

import static org.assertj.core.api.Assertions.assertThat;

class ConcurrencyTest {

    private static final int THREADS = 8;

    @TempDir
    Path dir;

    private static CoderChangesPayload payload(String type, String method) {
        return new CoderChangesPayload("t", "x.java", type, method, "java", method + "()", "void", "class",
            List.of(), List.of(), "return;", List.of(), List.of(), "", List.of(), List.of());
    }

    private static void runAll(List<Callable<WeaveResult>> jobs) throws Exception {
        ExecutorService pool = Executors.newFixedThreadPool(jobs.size());
        CountDownLatch start = new CountDownLatch(1);
        try {
            List<Future<WeaveResult>> futures = new ArrayList<>();
            for (Callable<WeaveResult> job : jobs) {
                futures.add(pool.submit(() -> {
                    start.await();
                    return job.call();
                }));
            }
            start.countDown();
            for (Future<WeaveResult> future : futures) {
                assertThat(future.get().status()).isIn("applied", "no_op");
            }
        } finally {
            pool.shutdownNow();
        }
    }

    @Test
    void parallelWeavesOfTheSameFileLoseNoUpdate() throws Exception {
        Path file = dir.resolve("Shared.java");
        List<Callable<WeaveResult>> jobs = new ArrayList<>();
        for (int i = 0; i < THREADS; i++) {
            CoderChangesPayload payload = payload("Shared", "m" + i);
            jobs.add(() -> JavaASTWeaver.weave(file, payload));
        }

        runAll(jobs);

        String result = Files.readString(file);
        for (int i = 0; i < THREADS; i++) {
            assertThat(result.split(" m" + i + "\\(", -1)).as("method m%d", i).hasSize(2);
        }
        assertThat(new SyntaxGate().problems(result)).isEmpty();
    }

    @Test
    void parallelWeavesOfDifferentFilesDoNotShareState() throws Exception {
        List<Callable<WeaveResult>> jobs = new ArrayList<>();
        for (int i = 0; i < THREADS * 2; i++) {
            String type = "Unit" + i;
            Path file = dir.resolve(type + ".java");
            CoderChangesPayload payload = payload(type, "run");
            jobs.add(() -> JavaASTWeaver.weave(file, payload));
        }

        runAll(jobs);

        for (int i = 0; i < THREADS * 2; i++) {
            assertThat(Files.readString(dir.resolve("Unit" + i + ".java"))).contains("class Unit" + i);
        }
    }
}
