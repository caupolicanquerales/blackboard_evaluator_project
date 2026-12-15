package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.ImportDeclaration;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.Set;

/**
 * Adds the payload's imports, validated by the Java grammar. Skipped as redundant: types
 * directly in {@code java.lang} (NOT its subpackages), types of the file's own package,
 * anything a wildcard import of the unit already covers, and exact duplicates. Malformed
 * import text is refused as PAYLOAD_INVALID instead of reaching the source. Returns
 * whether any import was added.
 */
public final class ImportWeaver {

    private static final String JAVA_LANG = "java.lang";

    private ImportWeaver() {
    }

    public static boolean apply(CompilationUnit cu, List<String> imports, PayloadParser parser) {
        boolean changed = false;
        for (String raw : imports.stream().filter(Objects::nonNull).toList()) {
            String text = raw.trim();
            if (text.isEmpty()) {
                continue;
            }
            ImportDeclaration declaration = parse(text, parser);
            if (redundant(cu, declaration)) {
                continue;
            }
            rejectClash(cu, declaration);
            cu.addImport(declaration);
            changed = true;
        }
        return changed;
    }

    /**
     * A single-type import is a name binding: a second import of another type under the same
     * simple name, or an import whose simple name is already a type declared in this file
     * (other than the very type imported), can never compile.
     */
    static void rejectClash(CompilationUnit cu, ImportDeclaration candidate) {
        clashesOf(cu, candidate).stream().findFirst().ifPresent(clash -> {
            throw new PayloadException(clash.message()).withHint(clash.hint());
        });
    }

    /** One import collision: the message and its repair hint. */
    private record Clash(String message, String hint) {
    }

    /** Every collision of {@code candidate} against the unit's imports and declared types. */
    private static List<Clash> clashesOf(CompilationUnit cu, ImportDeclaration candidate) {
        List<Clash> clashes = new ArrayList<>();
        if (candidate.isStatic() || candidate.isAsterisk()) {
            return clashes;
        }
        String simple = candidate.getName().getIdentifier();
        for (ImportDeclaration existing : cu.getImports()) {
            if (!existing.isStatic() && !existing.isAsterisk()
                    && existing.getName().getIdentifier().equals(simple)
                    && !existing.getNameAsString().equals(candidate.getNameAsString())) {
                clashes.add(new Clash("import '" + candidate.getNameAsString() + "' conflicts with import '"
                    + existing.getNameAsString() + "': both bind the simple name '" + simple + "'",
                    "use the fully qualified name of one of them in the code instead of importing it"));
            }
        }
        String ownPackage = cu.getPackageDeclaration().map(declared -> declared.getNameAsString()).orElse("");
        for (var type : cu.getTypes()) {
            String qualified = ownPackage.isEmpty() ? type.getNameAsString() : ownPackage + "." + type.getNameAsString();
            if (type.getNameAsString().equals(simple) && !qualified.equals(candidate.getNameAsString())) {
                clashes.add(new Clash("import '" + candidate.getNameAsString() + "' clashes with the type '"
                    + type.getNameAsString() + "' declared in this file",
                    "drop the import and spell the external type fully qualified"));
            }
        }
        return clashes;
    }

    /**
     * Re-checks imports once the weave is complete, with the same baseline-diff fairness as the
     * gates (N6): only imports THIS weave added can fail; a clash the file already had is a
     * warning, not a refusal of an unrelated weave. The structural gate still backstops any
     * pre-existing clash that reaches the rendered source.
     */
    public static void verify(WeaveContext ctx, CompilationUnit cu) {
        Set<String> baseline = ctx.snapshot().map(snapshot -> snapshot.importKeys).orElse(Set.of());
        for (ImportDeclaration declaration : cu.getImports()) {
            if (!baseline.contains(FileSnapshot.importKey(declaration))) {
                rejectClash(cu, declaration);
            } else {
                clashesOf(cu, declaration).forEach(clash ->
                    ctx.warn("pre-existing import clash (not introduced by this weave): " + clash.message()));
            }
        }
    }

    private static ImportDeclaration parse(String text, PayloadParser parser) {
        String bare = text.startsWith("import ") ? text.substring("import ".length()).trim() : text;
        if (bare.endsWith(";")) {
            bare = bare.substring(0, bare.length() - 1).trim();
        }
        try {
            return parser.importDeclaration("import " + bare + ";");
        } catch (RuntimeException ex) {
            throw new WeaveException(ErrorCode.PAYLOAD_INVALID, "Malformed import '" + text + "': "
                + ParseErrors.summary(ex.getMessage()), ex);
        }
    }

    private static boolean redundant(CompilationUnit cu, ImportDeclaration candidate) {
        for (ImportDeclaration existing : cu.getImports()) {
            if (existing.isStatic() == candidate.isStatic()
                    && existing.isAsterisk() == candidate.isAsterisk()
                    && existing.getNameAsString().equals(candidate.getNameAsString())) {
                return true;
            }
            // a wildcard already covers the member (static: Type.* covers Type.member)
            if (existing.isAsterisk() && !candidate.isAsterisk()
                    && existing.isStatic() == candidate.isStatic()
                    && qualifierOf(candidate).equals(existing.getNameAsString())) {
                return true;
            }
        }
        if (candidate.isStatic() || candidate.isAsterisk()) {
            return candidate.isAsterisk() && !candidate.isStatic()
                && JAVA_LANG.equals(candidate.getNameAsString());
        }
        String qualifier = qualifierOf(candidate);
        String ownPackage = cu.getPackageDeclaration().map(declared -> declared.getNameAsString()).orElse("");
        return JAVA_LANG.equals(qualifier) || (!ownPackage.isEmpty() && ownPackage.equals(qualifier));
    }

    private static String qualifierOf(ImportDeclaration declaration) {
        return declaration.getName().getQualifier().map(name -> name.asString()).orElse("");
    }
}
