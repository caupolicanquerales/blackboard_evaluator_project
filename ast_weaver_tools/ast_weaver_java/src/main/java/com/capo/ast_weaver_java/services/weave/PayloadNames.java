package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.expr.Name;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Derives the weaving coordinates - declared kind, type path, package - from the payload's
 * export string and the target path. Names and type-parameter clauses are read through the
 * JavaParser grammar, never split by hand, so legal identifiers (including {@code $}) and
 * nested bounds ({@code V extends Comparable<Map<K, V>>}) survive intact.
 */
public final class PayloadNames {

    private static final Set<String> KINDS =
        Set.of("class", "interface", "enum", "record", "exception", "annotation");

    private PayloadNames() {
    }

    /** The normalized declared kind; empty or null payloads default to {@code class}. */
    public static String normalizeKind(String kind) {
        String value = kind == null || kind.isBlank() ? "class" : kind.trim().toLowerCase(Locale.ROOT);
        if (!KINDS.contains(value)) {
            throw new PayloadException("Unsupported payload kind: " + kind);
        }
        return value;
    }

    /** The simple type name the payload claims to define: the last element of its type path. */
    public static String simpleTypeName(String export) {
        List<String> path = typePath(export);
        return path.get(path.size() - 1);
    }

    /**
     * The export's type path, outermost first. Qualifier segments up to the first
     * upper-case-initial segment are the package; from there on every segment is a type, so
     * {@code com.x.Outer.Inner} yields {@code [Outer, Inner]} and {@code com.x.Box} yields
     * {@code [Box]}. An export with no upper-case segment names its last segment.
     */
    public static List<String> typePath(String export) {
        return typePath(export, null, WeavePolicy.DEFAULT);
    }

    /** Like {@link #typePath(String)}, but the target file decides where the package ends (see {@link #firstTypeIndex}). */
    public static List<String> typePath(String export, Path targetPath, WeavePolicy policy) {
        List<String> segments = segmentsOf(export);
        int firstType = firstTypeIndex(segments, targetPath, policy);
        return List.copyOf(segments.subList(firstType, segments.size()));
    }

    public static String simpleTypeName(String export, Path targetPath, WeavePolicy policy) {
        List<String> path = typePath(export, targetPath, policy);
        return path.get(path.size() - 1);
    }

    /**
     * The export's declared type parameters, e.g. {@code com.x.Box<T>} yields {@code [T]} and
     * {@code Box<K, V extends Comparable<V>>} yields {@code [K, V extends Comparable<V>]}.
     * Empty when the export declares none.
     */
    public static List<String> typeParameters(String export) {
        int open = export.indexOf('<');
        if (open < 0) {
            return List.of();
        }
        try {
            return PayloadParser.standalone().typeParameters(export.substring(open).trim());
        } catch (RuntimeException ex) {
            throw new PayloadException("Cannot parse type parameters from export: " + export, ex);
        }
    }

    /**
     * The package a new file declares: the export's package qualifier when it has one,
     * otherwise the directory chain below the FIRST Maven/Gradle-style source root of the
     * target path ({@code src/<config>/java} - main, test, integration-test alike).
     * (seed-002 2026-11-16: the marker was hardcoded to src/main/java, so a created
     * support class under src/test/java landed WITHOUT a package; the frozen E2E test
     * importing it died on 'duplicate class'/'cannot access' and the whole domain could
     * not go green while the tool reported every splice applied.)
     */
    public static String packageOf(String export, Path targetPath) {
        return packageOf(export, targetPath, WeavePolicy.DEFAULT);
    }

    public static String packageOf(String export, Path targetPath, WeavePolicy policy) {
        List<String> segments = segmentsOf(export);
        int firstType = firstTypeIndex(segments, targetPath, policy);
        if (firstType > 0) {
            return String.join(".", segments.subList(0, firstType));
        }
        return packageOfPath(targetPath, policy);
    }

    /** The directory chain below the policy's source root, as a package name ("" outside any source root). */
    private static String packageOfPath(Path targetPath, WeavePolicy policy) {
        String normalized = targetPath.toAbsolutePath().normalize().toString().replace('\\', '/');
        Matcher matcher = policy.sourceRoot().matcher(normalized);
        if (!matcher.find()) {
            return "";
        }
        String inside = normalized.substring(matcher.end());
        int lastSlash = inside.lastIndexOf('/');
        return lastSlash < 0 ? "" : inside.substring(0, lastSlash).replace('/', '.');
    }

    /**
     * Where the package ends and the type path starts, decided by the strongest evidence first:
     * (1) a segment equal to the target file's base name (a public type lives in the file of
     * its name, whatever its capitalization); (2) the package the target's directory implies;
     * (3) the first upper-case-initial segment; (4) the last segment.
     */
    private static int firstTypeIndex(List<String> segments, Path targetPath, WeavePolicy policy) {
        if (targetPath != null && targetPath.getFileName() != null) {
            String file = targetPath.getFileName().toString();
            String base = file.endsWith(".java") ? file.substring(0, file.length() - 5) : file;
            int named = segments.indexOf(base);
            if (named >= 0) {
                return named;
            }
            List<String> implied = List.of(packageOfPath(targetPath, policy).split("\\.")).stream()
                .filter(part -> !part.isEmpty()).toList();
            if (!implied.isEmpty() && segments.size() > implied.size()
                    && segments.subList(0, implied.size()).equals(implied)) {
                return implied.size();
            }
        }
        for (int index = 0; index < segments.size(); index++) {
            if (Character.isUpperCase(segments.get(index).charAt(0))) {
                return index;
            }
        }
        return segments.size() - 1;
    }

    private static List<String> segmentsOf(String export) {
        int open = export.indexOf('<');
        String head = (open > 0 ? export.substring(0, open) : export).trim();
        Name name;
        try {
            name = PayloadParser.standalone().name(head);
        } catch (RuntimeException ex) {
            throw new PayloadException("Cannot derive a Java type name from export: " + export, ex);
        }
        List<String> segments = new ArrayList<>();
        Optional<Name> current = Optional.of(name);
        while (current.isPresent()) {
            segments.add(0, current.get().getIdentifier());
            current = current.get().getQualifier();
        }
        return segments;
    }
}
