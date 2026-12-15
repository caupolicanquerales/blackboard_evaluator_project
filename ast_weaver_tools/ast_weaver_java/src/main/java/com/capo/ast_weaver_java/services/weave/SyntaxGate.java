package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.JavaParser;
import com.github.javaparser.ParserConfiguration;
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.type.TypeParameter;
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
import java.util.Collections;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.Set;
import java.util.function.Supplier;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The JDK's own compiler, in memory: every question about the rendered file is answered by
 * the language's final authority, with line numbers, before anything is written. ONE run
 * answers all of them ({@link #analyze}): the parser first and, when the file parses,
 * attribution and flow analysis against the given classpath (none = empty). Nothing is emitted.
 * The diagnostics are classified once, by compiler code, into a {@link GateReport}.
 * Fails CLOSED: if the compiler is missing or breaks, the gate throws instead of answering
 * "no problems".
 */
public final class SyntaxGate {

    /**
     * Codes that hold without any classpath: duplicate declarations, erasure clashes, illegal
     * modifier combinations, bodies vs abstractness, public type vs file name, final
     * reassignment, record canonical constructors, cyclic inheritance.
     */
    private static final Set<String> STRUCTURAL_CODES = Set.of(
        "already.defined", "already.defined.single.import", "already.defined.this.unit", "duplicate.class",
        "name.clash.same.erasure", "name.clash.same.erasure.no.override", "name.clash.same.erasure.no.hide",
        "class.public.should.be.in.file", "mod.not.allowed.here", "illegal.combination.of.modifiers",
        "missing.meth.body.or.decl.abstract", "abstract.meth.cant.have.body", "intf.meth.cant.have.body",
        "native.meth.cant.have.body", "cant.assign.val.to.var", "cant.assign.val.to.final.var",
        "invalid.canonical.constructor.in.record", "enum.no.finalize", "cyclic.inheritance",
        "override.weaker.access");

    private static final String ERROR_PREFIX = "compiler.err.";

    private final Supplier<JavaCompiler> compilerSource;
    private JavaCompiler compiler;

    public SyntaxGate() {
        this(ToolProvider::getSystemJavaCompiler);
    }

    SyntaxGate(Supplier<JavaCompiler> compilerSource) {
        this.compilerSource = compilerSource;
    }

    /** The file's syntax errors as {@code "line N: message"}; parse only (a cheap check for callers that need nothing else). */
    public synchronized List<String> problems(String source) {
        return GateReport.render(run(source, "WeaveGate.java", null, false, null).of(GateReport.Category.SYNTAX))
            .stream().map(line -> line.replaceFirst(" \\[[^\\]]*\\]", "")).toList();
    }

    /**
     * Single compiler pass: parse, then (when the file parses) attribute it against
     * {@code classpath} ({@code null} = empty). The file name must match its public type.
     */
    public synchronized GateReport analyze(String source, String fileName, String classpath) {
        return analyze(source, fileName, classpath, null);
    }

    /** As above, compiled at {@code release} ({@code javac --release}; {@code null} = the running JDK's level). */
    public synchronized GateReport analyze(String source, String fileName, String classpath, String release) {
        GateReport report = run(source, fileName, classpath == null ? "" : classpath, true, release);
        return reclassifyLocalSymbols(report, source);
    }

    private GateReport run(String source, String fileName, String classpath, boolean attribute, String release) {
        JavaCompiler javac = compiler();
        List<Diagnostic<? extends JavaFileObject>> diagnostics = new ArrayList<>();
        // N15: the diagnostics the PARSE phase emitted, by identity. Anything added later is
        // attribution. Phase membership, not arrival position, decides SYNTAX.
        Set<Diagnostic<? extends JavaFileObject>> parsePhase =
            Collections.newSetFromMap(new IdentityHashMap<>());
        int syntaxErrors;
        try {
            List<String> options = new ArrayList<>(classpath == null ? List.of("-proc:none")
                : List.of("-proc:none", "-Xlint:none", "-classpath", classpath));
            if (release != null) {
                options.addAll(List.of("--release", release));
            }
            JavacTask task = (JavacTask) javac.getTask(new StringWriter(), null, diagnostics::add, options,
                List.of(), List.of(new InMemorySource(fileName, source)));
            task.parse();
            parsePhase.addAll(diagnostics);
            syntaxErrors = (int) diagnostics.stream().filter(SyntaxGate::isError).count();
            if (attribute && syntaxErrors == 0) {
                task.analyze();
            }
        } catch (RuntimeException | IOException unusableGate) {
            throw new GateUnavailableException("Syntax gate failed internally: " + unusableGate
                + "; refusing to write unvalidated source", unusableGate);
        }
        List<GateReport.Finding> findings = new ArrayList<>();
        for (Diagnostic<? extends JavaFileObject> diagnostic : diagnostics) {
            if (!isError(diagnostic)) {
                continue;
            }
            String code = codeOf(diagnostic);
            GateReport.Category category = parsePhase.contains(diagnostic)
                ? GateReport.Category.SYNTAX : classify(code);
            findings.add(new GateReport.Finding(category, code, diagnostic.getLineNumber(),
                concise(diagnostic.getMessage(Locale.ROOT))));
        }
        return new GateReport(findings);
    }

    /** By compiler code, once: structural list, unresolved symbols/packages, everything else semantic. */
    static GateReport.Category classify(String code) {
        if (STRUCTURAL_CODES.contains(code)) {
            return GateReport.Category.STRUCTURAL;
        }
        if (code.startsWith("cant.resolve") || code.equals("doesnt.exist")) {
            return GateReport.Category.UNRESOLVED;
        }
        return GateReport.Category.SEMANTIC;
    }

    /** The {@code symbol: <kind> <name>} detail javac folds into a cannot-find-symbol message. */
    private static final Pattern SYMBOL = Pattern.compile(
        "symbol:\\s*(class|interface|variable|method|constructor)\\s+([A-Za-z_$][A-Za-z0-9_$]*)");



    /**
     * N7: a cannot-find-symbol error whose missing symbol is provably LOCAL to the compilation
     * unit holds with an empty classpath, so it is a hard {@code STRUCTURAL} failure even without
     * {@code --classpath} — not an "unresolved (no classpath)" warning that lets broken code be
     * written. The decidable local case is a TYPE PARAMETER declared somewhere in the file but
     * used out of scope (e.g. {@code <T> T a()} next to {@code T b()}): javac cannot resolve it
     * with any classpath, so it is a genuine local scope error.
     *
     * <p>A type name that is declared NOWHERE is deliberately left {@code UNRESOLVED}: it is
     * indistinguishable from a same-package sibling that does not exist yet in a TDD flow (the
     * suite weaves {@code extends Base<A>} / {@code save(A a, B b)} with unresolved single-letter
     * externals on purpose), so failing on it would block legitimate weaves.
     */
    private GateReport reclassifyLocalSymbols(GateReport report, String source) {
        if (report.of(GateReport.Category.UNRESOLVED).isEmpty()) {
            return report;
        }
        CompilationUnit unit;
        try {
            unit = new JavaParser(new ParserConfiguration()
                .setLanguageLevel(ParserConfiguration.LanguageLevel.BLEEDING_EDGE)).parse(source).getResult()
                .orElse(null);
        } catch (RuntimeException unparseable) {
            unit = null;
        }
        if (unit == null) {
            return report;   // cannot ground locality; leave the classification as javac gave it
        }
        Set<String> declaredTypeParameters = new HashSet<>();
        unit.findAll(TypeParameter.class).forEach(parameter -> declaredTypeParameters.add(parameter.getNameAsString()));
        if (declaredTypeParameters.isEmpty()) {
            return report;
        }
        List<GateReport.Finding> reclassified = new ArrayList<>();
        for (GateReport.Finding finding : report.findings()) {
            Matcher matcher = SYMBOL.matcher(finding.message());
            boolean localScopeError = finding.category() == GateReport.Category.UNRESOLVED
                && matcher.find()
                && (matcher.group(1).equals("class") || matcher.group(1).equals("interface"))
                && declaredTypeParameters.contains(matcher.group(2));
            reclassified.add(localScopeError
                ? new GateReport.Finding(GateReport.Category.STRUCTURAL, finding.code(), finding.line(),
                    finding.message())
                : finding);
        }
        return new GateReport(reclassified);
    }

    /** First line of javac's message plus its symbol/required/found/reason details, on one line. */
    static String concise(String raw) {
        List<String> lines = raw.lines().map(String::strip).filter(line -> !line.isEmpty()).toList();
        if (lines.isEmpty()) {
            return "unknown compiler error";
        }
        List<String> details = lines.stream().skip(1)
            .filter(line -> line.startsWith("symbol:") || line.startsWith("required:")
                || line.startsWith("found:") || line.startsWith("reason:"))
            .map(line -> line.replaceAll("\\s+", " ")).toList();
        return details.isEmpty() ? lines.get(0) : lines.get(0) + " (" + String.join("; ", details) + ")";
    }

    private static String codeOf(Diagnostic<? extends JavaFileObject> diagnostic) {
        String code = diagnostic.getCode() == null ? "unknown" : diagnostic.getCode();
        return code.startsWith(ERROR_PREFIX) ? code.substring(ERROR_PREFIX.length()) : code;
    }

    private static boolean isError(Diagnostic<? extends JavaFileObject> diagnostic) {
        return diagnostic.getKind() == Diagnostic.Kind.ERROR;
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
