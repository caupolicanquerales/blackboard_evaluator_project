package com.capo.ast_weaver_java.services.weave;

import com.sun.source.util.JavacTask;

import javax.tools.Diagnostic;
import javax.tools.JavaCompiler;
import javax.tools.JavaFileObject;
import javax.tools.SimpleJavaFileObject;
import javax.tools.ToolProvider;
import java.io.IOException;
import java.io.StringWriter;
import java.net.URI;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.function.Supplier;

/**
 * The JDK's own compiler, in memory: every question about the rendered file is answered by
 * the language's final authority, with line numbers, before anything is written.
 * <ul>
 *   <li>{@link #problems} - parse only. Unresolved types are irrelevant at this stage,
 *       which is what lets it run without any project classpath.</li>
 *   <li>{@link #semanticProblems} - optional attribution and flow analysis against a
 *       classpath (undefined symbols, wrong types, final reassignment, unimplemented
 *       abstract methods). Nothing is emitted.</li>
 * </ul>
 * Fails CLOSED: if the compiler is missing or breaks, the gate throws instead of
 * answering "no problems".
 */
public final class SyntaxGate {

    private final Supplier<JavaCompiler> compilerSource;
    private JavaCompiler compiler;

    public SyntaxGate() {
        this(ToolProvider::getSystemJavaCompiler);
    }

    SyntaxGate(Supplier<JavaCompiler> compilerSource) {
        this.compilerSource = compilerSource;
    }

    /** The file's syntax errors as {@code "line N: message"}; empty when it parses. */
    public synchronized List<String> problems(String source) {
        return run(source, "WeaveGate.java", List.of("-proc:none"), false);
    }

    /** The file's semantic errors against {@code classpath}; the file name must match its public type. */
    public synchronized List<String> semanticProblems(String source, String fileName, String classpath) {
        return run(source, fileName, List.of("-proc:none", "-Xlint:none", "-classpath", classpath), true);
    }

    private List<String> run(String source, String fileName, List<String> options, boolean analyze) {
        JavaCompiler javac = compiler();
        List<Diagnostic<? extends JavaFileObject>> diagnostics = new ArrayList<>();
        try {
            JavacTask task = (JavacTask) javac.getTask(new StringWriter(), null, diagnostics::add, options,
                List.of(), List.of(new InMemorySource(fileName, source)));
            task.parse();
            if (analyze && !hasErrors(diagnostics)) {
                task.analyze();
            }
        } catch (RuntimeException | IOException unusableGate) {
            throw new GateUnavailableException("Syntax gate failed internally: " + unusableGate
                + "; refusing to write unvalidated source", unusableGate);
        }
        List<String> problems = new ArrayList<>();
        for (Diagnostic<? extends JavaFileObject> diagnostic : diagnostics) {
            if (diagnostic.getKind() == Diagnostic.Kind.ERROR) {
                problems.add("line " + diagnostic.getLineNumber() + ": " + diagnostic.getMessage(Locale.ROOT));
            }
        }
        return problems;
    }

    private static boolean hasErrors(List<Diagnostic<? extends JavaFileObject>> diagnostics) {
        return diagnostics.stream().anyMatch(diagnostic -> diagnostic.getKind() == Diagnostic.Kind.ERROR);
    }

    private JavaCompiler compiler() {
        if (compiler == null) {
            compiler = compilerSource.get();
        }
        if (compiler == null) {
            throw new GateUnavailableException("Syntax gate unavailable: no system Java compiler"
                + " (run the weaver on a JDK, not a JRE); refusing to write unvalidated source", null);
        }
        return compiler;
    }

    private static final class InMemorySource extends SimpleJavaFileObject {

        private final String code;

        InMemorySource(String fileName, String code) {
            super(URI.create("mem:///" + fileName), Kind.SOURCE);
            this.code = code;
        }

        @Override
        public CharSequence getCharContent(boolean ignoreEncodingErrors) {
            return code;
        }
    }
}
