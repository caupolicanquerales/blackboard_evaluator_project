package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.JavaParser;
import com.github.javaparser.ParseProblemException;
import com.github.javaparser.ParseResult;
import com.github.javaparser.ParserConfiguration;
import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.Modifier;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.ImportDeclaration;
import com.github.javaparser.ast.body.CallableDeclaration;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.ConstructorDeclaration;
import com.github.javaparser.ast.body.MethodDeclaration;
import com.github.javaparser.ast.body.Parameter;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.expr.AnnotationExpr;
import com.github.javaparser.ast.expr.Name;
import com.github.javaparser.ast.nodeTypes.NodeWithModifiers;
import com.github.javaparser.ast.stmt.BlockStmt;
import com.github.javaparser.ast.type.ClassOrInterfaceType;
import com.github.javaparser.ast.type.Type;

import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.function.Supplier;

/**
 * The grammar gateway: the only class in the weaver that touches the JavaParser facade,
 * and the only place (besides {@link MemberIdentity}) that knows how payload text becomes
 * AST nodes. Owns the language level and the member-context ladder:
 * <ol>
 *   <li>a member as written,</li>
 *   <li>a member whose missing terminator is supplied,</li>
 *   <li>the owner-specific context a member can only parse inside (compact constructors in
 *       a record, enum constants in an enum),</li>
 *   <li>a whole class body, for one entry carrying several declarations.</li>
 * </ol>
 * No rung pattern-matches text; a legal Java shape is accepted by some grammar context or
 * the error names the member and every rung that rejected it. New shapes never need a new
 * rung - only a genuinely new JLS member context does.
 */
public final class PayloadParser {

    private final JavaParser parser;

    PayloadParser(JavaParser parser) {
        this.parser = parser;
    }

    /** A parser with the weaver's language level and no shared state, for static helpers. */
    static PayloadParser standalone() {
        return new PayloadParser(new JavaParser(
            new ParserConfiguration().setLanguageLevel(ParserConfiguration.LanguageLevel.BLEEDING_EDGE)));
    }

    /** Mirrors the facade's behavior: a failed or empty parse becomes a ParseProblemException. */
    private static <T> T unwrap(ParseResult<T> result) {
        if (result.isSuccessful() && result.getResult().isPresent()) {
            return result.getResult().get();
        }
        throw new ParseProblemException(result.getProblems());
    }

    // --- whole-source entry points ---

    public CompilationUnit compilationUnit(String source) {
        return unwrap(parser.parse(source));
    }

    // --- the member ladder ---

    public List<BodyDeclaration<?>> members(List<String> rawMembers, String ladderKind,
            String holderType) {
        List<BodyDeclaration<?>> out = new ArrayList<>();
        for (String member : rawMembers) {
            if (member != null && !member.isBlank()) {
                out.addAll(member(member.trim(), ladderKind, holderType));
            }
        }
        return out;
    }

    public List<BodyDeclaration<?>> member(String text, String ladderKind, String holderType) {
        List<BodyDeclaration<?>> parsed = memberLadder(text, ladderKind, holderType);
        rejectDeadConstructor(parsed, ladderKind, holderType);
        return parsed;
    }

    /**
     * Last-line-of-defense against the dead-compact-constructor shape: a VOID member
     * method named exactly like its class/record/enum holder parses as legal Java but
     * can never run as a constructor - every invariant it spells is silently dead
     * (2026-11-16: six records shipped guardless because this tool synthesized
     * `public void <Type>(...)` for every compact-constructor payload). Interface
     * ladderKind is exempt: a void method named like an interface is a legal, if odd,
     * abstract member. Rejection rides the payload-reject bounce: zero attempts charged.
     */
    static void rejectDeadConstructor(List<BodyDeclaration<?>> parsed, String ladderKind,
            String holderType) {
        if (holderType == null || holderType.isBlank() || "interface".equals(ladderKind)
                || "annotation".equals(ladderKind)) {
            return;
        }
        for (BodyDeclaration<?> member : parsed) {
            if (member instanceof MethodDeclaration method
                    && method.getType().isVoidType()
                    && method.getNameAsString().equals(holderType)) {
                throw new IllegalArgumentException("Payload member '" + method.getNameAsString()
                    + "(...)' is a VOID METHOD named like its " + holderType + " - it can never"
                    + " run as a constructor and the invariants it spells are silently dead."
                    + " Spell a compact constructor as '" + holderType + "(...)' (no return"
                    + " type) or a real constructor via the constructor-shaped payload; this"
                    + " payload is rejected without charging an attempt");
            }
        }
    }

    private List<BodyDeclaration<?>> memberLadder(String text, String ladderKind,
            String holderType) {
        String holder = holderType == null || holderType.isBlank() ? "WeaverProbe" : holderType;
        List<String> errors = new ArrayList<>();

        if ("annotation".equals(ladderKind)) {
            // `String value() default "x";` only parses as an annotation member, and a
            // re-woven file holds exactly that node type - so try it first.
            List<BodyDeclaration<?>> members = attempt(errors, "annotation body",
                () -> probeMembers("@interface " + holder + " {\n" + text + "\n}", holder));
            if (members != null && !members.isEmpty()) {
                return members;
            }
        }
        List<BodyDeclaration<?>> parsed = attempt(errors, "member",
            () -> List.of(bodyDeclaration(text)));
        if (parsed != null) {
            if (!"interface".equals(ladderKind) && !"annotation".equals(ladderKind)) {
                defaultPublicVisibility(parsed);   // interface members stay implicitly public
            }
            return parsed;
        }
        if (mayNeedTerminator(text)) {
            parsed = attempt(errors, "member with ';' appended",
                () -> List.of(bodyDeclaration(text + ";")));
            if (parsed != null) {
                return parsed;
            }
        }
        if ("record".equals(ladderKind)) {
            parsed = attempt(errors, "record body",
                () -> probeMembers("record " + holder + "(String __weaverComponent) {\n" + text + "\n}", holder));
            if (parsed != null && !parsed.isEmpty()) {
                return parsed;
            }
        }
        if ("enum".equals(ladderKind)) {
            parsed = attempt(errors, "enum body",
                () -> probeMembers("enum " + holder + " {\n" + text + "\n}", holder));
            if (parsed != null && !parsed.isEmpty()) {
                return parsed;
            }
        }
        parsed = attempt(errors, "class body",
            () -> probeMembers("class " + holder + " {\n" + text + "\n}", holder));
        if (parsed != null && !parsed.isEmpty()) {
            return parsed;
        }
        throw new IllegalArgumentException("Payload member does not parse inside " + holder + ": "
            + String.join(" || ", errors) + " | member: " + ParseErrors.head(text));
    }

    // --- single-node grammar entry points used by the merging stages ---

    /**
     * Blackboard convention: a members[] method/constructor the payload spells WITHOUT a
     * visibility modifier is a PUBLIC API member - frozen tests consume table bindings
     * across packages, and Java's package-private default turns a table-faithful member
     * string into a cross-package compile error the blamed CONSUMER (a completed unit)
     * can never fix (live 2026-11-12: "String headerName() {...}" members entry landed
     * package-private and the use case unit died on 'is not public'). Explicit modifiers
     * are always honored; fields are untouched.
     */
    @SuppressWarnings("rawtypes")
    static void defaultPublicVisibility(List<BodyDeclaration<?>> members) {
        for (BodyDeclaration<?> member : members) {
            if (!(member instanceof MethodDeclaration) && !(member instanceof ConstructorDeclaration)) {
                continue;
            }
            NodeWithModifiers raw = (NodeWithModifiers) member;
            boolean hasVisibility = ((List<Modifier>) raw.getModifiers()).stream()
                .map(Modifier::getKeyword)
                .anyMatch(k -> k == Modifier.Keyword.PUBLIC
                    || k == Modifier.Keyword.PROTECTED || k == Modifier.Keyword.PRIVATE);
            if (!hasVisibility) {
                raw.addModifier(Modifier.Keyword.PUBLIC);
            }
        }
    }

    /**
     * A constructor body: unlike a method body it may open with {@code super(...)} or
     * {@code this(...)}, which only the constructor grammar accepts - so the text is read
     * as the body of a probe constructor.
     */
    public BlockStmt constructorBody(String text) {
        try {
            BodyDeclaration<?> probe = bodyDeclaration("__WeaverProbe() {\n" + text + "\n}");
            if (probe instanceof ConstructorDeclaration constructor) {
                return constructor.getBody().clone();
            }
            throw new IllegalArgumentException("body closes the probe constructor early");
        } catch (RuntimeException ex) {
            throw new IllegalArgumentException("Coder payload body does not parse as a constructor body: "
                + ParseErrors.firstLineOf(ex.getMessage()), ex);
        }
    }

    public Name name(String text) {
        return unwrap(parser.parseName(text));
    }

    public ClassOrInterfaceType classType(String text) {
        return unwrap(parser.parseClassOrInterfaceType(text));
    }

    public ImportDeclaration importDeclaration(String text) {
        return unwrap(parser.parseImport(text));
    }

    /** The parameter clauses of a type-parameter list given as {@code <K, V extends Comparable<V>>}. */
    public List<String> typeParameters(String bracketed) {
        TypeDeclaration<?> probe = typeDeclaration("class __WeaverProbe" + bracketed + " {}");
        return ((ClassOrInterfaceDeclaration) probe).getTypeParameters().stream()
            .map(Object::toString).toList();
    }

    /**
     * A signature read as a callable by the real grammar: a full declaration parses as a
     * method (return type, modifiers, type parameters, throws), the bare contract spelling
     * ({@code from(Foo f)}, {@code static from(Foo f)}) parses as a constructor-shaped
     * callable that still carries its modifiers, type parameters, parameters and throws.
     */
    public Optional<CallableDeclaration<?>> signatureCallable(String signature) {
        if (signature == null || signature.isBlank()) {
            return Optional.empty();
        }
        String text = signature.trim();
        if (text.endsWith(";")) {
            text = text.substring(0, text.length() - 1).trim();
        }
        // Lenient on purpose: the bare spelling `static from(Foo f)` is grammatically a
        // constructor with a `static` modifier, which JavaParser's validator flags while
        // still producing the node. Only a missing node means "not a callable".
        return parser.parseBodyDeclaration(text + " {}").getResult()
            .filter(CallableDeclaration.class::isInstance)
            .map(parsed -> (CallableDeclaration<?>) parsed);
    }

    public BodyDeclaration<?> bodyDeclaration(String text) {
        return unwrap(parser.parseBodyDeclaration(text));
    }

    public Type type(String text) {
        return unwrap(parser.parseType(text));
    }

    public Parameter parameter(String declaration) {
        return unwrap(parser.parseParameter(declaration));
    }

    public MethodDeclaration methodDeclaration(String declaration) {
        return unwrap(parser.parseMethodDeclaration(declaration));
    }

    public TypeDeclaration<?> typeDeclaration(String declaration) {
        return unwrap(parser.parseTypeDeclaration(declaration));
    }

    public AnnotationExpr annotation(String text) {
        return unwrap(parser.parseAnnotation("@" + text));
    }

    public BlockStmt body(String text) {
        try {
            return unwrap(parser.parseBlock("{\n" + text + "\n}"));
        } catch (RuntimeException ex) {
            throw new IllegalArgumentException("Coder payload body does not parse as a method body: "
                + ParseErrors.firstLineOf(ex.getMessage()), ex);
        }
    }

    // --- signature realm ---

    /** The text between the parentheses of a payload signature, e.g. {@code "double rate"}. */
    public static String rawParameters(String signature) {
        int open = signature.indexOf('(');
        int close = signature.lastIndexOf(')');
        return (open < 0 || close < open) ? "" : signature.substring(open + 1, close).trim();
    }

    /**
     * The payload's signature parameters, read by the grammar: first as a callable
     * declaration (annotations, generics, throws and varargs all handled by the parser),
     * then through a wrapper declaration, and only for type-only lists
     * ({@code calculateTax(String)}) through a splitter that respects generics,
     * parentheses and literals.
     */
    public Optional<List<Parameter>> signatureParameters(String signature) {
        if (signature == null || signature.isBlank()) {
            return Optional.empty();
        }
        Optional<CallableDeclaration<?>> callable = signatureCallable(signature);
        if (callable.isPresent()) {
            return Optional.of(new ArrayList<>(callable.get().getParameters()));
        }
        String parameters = rawParameters(signature);
        if (parameters.isEmpty()) {
            return Optional.of(List.of());
        }
        try {
            MethodDeclaration probe = methodDeclaration("public void __weaverProbe__(" + parameters + ");");
            return Optional.of(new ArrayList<>(probe.getParameters()));
        } catch (RuntimeException grammar) {
            // fall through: type-only lists such as `calculateTax(String)`
        }
        List<Parameter> parsed = new ArrayList<>();
        for (String declaration : typeOnlyParameters(parameters)) {
            parsed.add(toParameter(declaration, signature));
        }
        return Optional.of(parsed);
    }

    /**
     * Splits a type-only parameter list. Reference types go through the grammar as the
     * type arguments of a probe type (the parser decides where each one ends); lists
     * mentioning primitives fall back to a scanner that tracks generic depth only outside
     * parentheses and literals, so {@code >>}, {@code ->} and comparisons inside
     * annotation arguments never unbalance it.
     */
    private List<String> typeOnlyParameters(String parameters) {
        try {
            return classType("__WeaverProbe<" + parameters + ">").getTypeArguments().orElseThrow()
                .stream().map(Type::asString).toList();
        } catch (RuntimeException primitiveOrOther) {
            return TypeListScanner.split(parameters);
        }
    }

    // --- ladder internals ---

    private List<BodyDeclaration<?>> probeMembers(String source, String holder) {
        List<BodyDeclaration<?>> found = new ArrayList<>();
        unwrap(parser.parse(source)).findAll(TypeDeclaration.class).stream()
            .filter(type -> type.getNameAsString().equals(holder))
            .findFirst()
            .ifPresent(type -> found.addAll(TypeDeclarations.all(type)));
        return found;
    }

    private static List<BodyDeclaration<?>> attempt(List<String> errors, String rung,
            Supplier<List<BodyDeclaration<?>>> parse) {
        try {
            return parse.get();
        } catch (RuntimeException ex) {
            String line = ParseErrors.firstLineOf(ex.getMessage());
            if (line.length() > 160) {
                line = line.substring(0, 160) + "...";
            }
            errors.add(rung + ": " + line);
            return null;
        }
    }

    private static boolean mayNeedTerminator(String text) {
        return !text.endsWith(";") && !text.endsWith("}") && !text.endsWith("{")
            && !text.endsWith(")") && !text.endsWith(",");
    }

    private Parameter toParameter(String declaration, String signature) {
        try {
            return parameter(declaration);
        } catch (RuntimeException typeOnly) {
            try {
                return parameter(declaration + " p");
            } catch (RuntimeException malformed) {
                throw new IllegalStateException("Malformed signature: " + signature, malformed);
            }
        }
    }
}
