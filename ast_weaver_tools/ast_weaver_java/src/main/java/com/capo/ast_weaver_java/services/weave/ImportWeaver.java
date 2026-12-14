package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.ImportDeclaration;

import java.util.List;
import java.util.Objects;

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
            cu.addImport(declaration);
            changed = true;
        }
        return changed;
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
                + ParseErrors.firstLineOf(ex.getMessage()), ex);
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
