package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.CompilationUnit;
import com.github.javaparser.ast.ImportDeclaration;
import com.github.javaparser.ast.body.BodyDeclaration;
import com.github.javaparser.ast.body.ClassOrInterfaceDeclaration;
import com.github.javaparser.ast.body.EnumConstantDeclaration;
import com.github.javaparser.ast.body.EnumDeclaration;
import com.github.javaparser.ast.body.RecordDeclaration;
import com.github.javaparser.ast.body.TypeDeclaration;
import com.github.javaparser.ast.comments.Comment;
import com.github.javaparser.ast.nodeTypes.NodeWithAnnotations;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;

/**
 * The target file as it was loaded: its text, and for every type (nested ones included) where
 * its header, body and members sit in that text and how each member printed. The weave edits
 * the AST freely; {@link RangeRenderer} then compares the woven AST with this snapshot and
 * rewrites ONLY the text ranges of what changed, so everything else in the file stays
 * byte-identical - without recording the whole file's lexical layout, which is what made
 * large files slow.
 */
final class FileSnapshot {

    /**
     * A member as loaded: the node, the text range it occupies (leading comment and same-line trailing
     * comment included), how it printed, and that trailing comment's text ("" when there is none), which
     * a re-emitted member keeps (D5/D6).
     */
    record MemberState(BodyDeclaration<?> node, int start, int end, String printed, BodyState body,
            String trailing, String header, String annotations) {
    }

    /** A callable's body as loaded: where it sits in the text and how it printed on its own. */
    record BodyState(int start, int end, String printed) {
    }

    /** A type as loaded. {@code bodyOpen}/{@code closeBrace} are offsets of its braces. */
    record TypeState(String signature, int typeBegin, int bodyOpen, int closeBrace, int depth,
            List<MemberState> members, List<EnumConstantDeclaration> entries, List<String> entryPrinted,
            List<int[]> entrySpans, int enumSemicolon) {
    }

    final String source;
    final LineIndex lines;
    final Set<String> importKeys = new HashSet<>();
    int packageEnd = -1;
    int lastImportEnd = -1;
    final List<TypeDeclaration<?>> topLevel = new ArrayList<>();
    final Map<TypeDeclaration<?>, TypeState> types = new IdentityHashMap<>();
    private boolean complete = true;

    private FileSnapshot(String source) {
        this.source = source;
        this.lines = new LineIndex(source);
    }

    /** Whether every node had a position; a snapshot that is not complete cannot drive range rendering. */
    boolean complete() {
        return complete;
    }

    static FileSnapshot take(String source, CompilationUnit cu) {
        FileSnapshot snapshot = new FileSnapshot(source);
        cu.getPackageDeclaration().flatMap(declared -> declared.getRange())
            .ifPresent(range -> snapshot.packageEnd = snapshot.lines.endOffset(range));
        for (ImportDeclaration declaration : cu.getImports()) {
            snapshot.importKeys.add(importKey(declaration));
            declaration.getRange().ifPresent(range ->
                snapshot.lastImportEnd = Math.max(snapshot.lastImportEnd, snapshot.lines.endOffset(range)));
        }
        for (TypeDeclaration<?> type : cu.getTypes()) {
            snapshot.topLevel.add(type);
            snapshot.register(type, 0);
        }
        return snapshot;
    }

    static String importKey(ImportDeclaration declaration) {
        return (declaration.isStatic() ? "static " : "") + declaration.getNameAsString()
            + (declaration.isAsterisk() ? ".*" : "");
    }

    private void register(TypeDeclaration<?> type, int depth) {
        if (type.getRange().isEmpty() || type.getName().getRange().isEmpty()) {
            complete = false;
            return;
        }
        int begin = lines.startOffset(type.getRange().get());
        int closeBrace = lines.endOffset(type.getRange().get()) - 1;
        int bodyOpen = bodyOpenAfter(source, lines.endOffset(type.getName().getRange().get()));
        List<MemberState> members = new ArrayList<>();
        for (BodyDeclaration<?> member : type.getMembers()) {
            Optional<int[]> span = spanOf(member);
            if (span.isEmpty()) {
                complete = false;
                return;
            }
            boolean nested = member instanceof TypeDeclaration<?>;
            int declared = lines.endOffset(member.getRange().get());
            String trailing = source.substring(declared, span.get()[1]).strip();
            members.add(new MemberState(member, span.get()[0], span.get()[1], nested ? null : member.toString(),
                nested ? null : bodyOf(member), trailing, innerCommentHeader(member, span.get()[0]),
                annotationsOf(member)));
            if (nested) {
                register((TypeDeclaration<?>) member, depth + 1);
            }
        }
        List<EnumConstantDeclaration> entries = new ArrayList<>();
        List<String> entryPrinted = new ArrayList<>();
        List<int[]> entrySpans = new ArrayList<>();
        int enumSemicolon = -1;
        if (type instanceof EnumDeclaration enumType) {
            for (EnumConstantDeclaration entry : enumType.getEntries()) {
                entries.add(entry);
                entryPrinted.add(entry.toString());
                Optional<int[]> span = spanOf(entry);
                if (span.isEmpty()) {
                    complete = false;
                    return;
                }
                entrySpans.add(span.get());
            }
            int afterEntries = entrySpans.isEmpty() ? bodyOpen + 1 : entrySpans.get(entrySpans.size() - 1)[1];
            enumSemicolon = semicolonAfter(source, afterEntries);
        }
        if (bodyOpen < 0 || closeBrace < bodyOpen) {
            complete = false;
            return;
        }
        types.put(type, new TypeState(signatureOf(type), begin, bodyOpen, closeBrace, depth, members, entries,
            entryPrinted, entrySpans, enumSemicolon));
    }

    /** The offset of the {@code ';'} that closes an enum's constant list, or -1 when there is none. */
    private static int semicolonAfter(String source, int from) {
        int i = from;
        while (i < source.length()) {
            char c = source.charAt(i);
            if (Character.isWhitespace(c)) {
                i++;
            } else if (c == '/' && i + 1 < source.length() && source.charAt(i + 1) == '/') {
                int nl = source.indexOf('\n', i);
                i = nl < 0 ? source.length() : nl + 1;
            } else if (c == '/' && i + 1 < source.length() && source.charAt(i + 1) == '*') {
                int close = source.indexOf("*/", i + 2);
                i = close < 0 ? source.length() : close + 2;
            } else {
                return c == ';' ? i : -1;
            }
        }
        return -1;
    }

    private BodyState bodyOf(BodyDeclaration<?> member) {
        com.github.javaparser.ast.stmt.BlockStmt body = null;
        if (member instanceof com.github.javaparser.ast.body.MethodDeclaration method) {
            body = method.getBody().orElse(null);
        } else if (member instanceof com.github.javaparser.ast.body.ConstructorDeclaration constructor) {
            body = constructor.getBody();
        } else if (member instanceof com.github.javaparser.ast.body.CompactConstructorDeclaration compact) {
            body = compact.getBody();
        }
        if (body == null || body.getRange().isEmpty()) {
            return null;
        }
        return new BodyState(lines.startOffset(body.getRange().get()), lines.endOffset(body.getRange().get()),
            body.toString());
    }

    /** The annotations of a member as one printed string: the identity a re-emitted member must keep (D7). */
    static String annotationsOf(BodyDeclaration<?> member) {
        if (!(member instanceof NodeWithAnnotations<?> annotated)) {
            return "";
        }
        return String.join("\n", annotated.getAnnotations().stream().map(Object::toString).toList());
    }

    /**
     * D7: when a comment sits between a member's annotations and its declaration, the text from the
     * member's start up to the declaration (annotations and that comment) is kept, so a re-emitted member
     * prints its comment where it was. Null when there is no such comment.
     */
    private String innerCommentHeader(BodyDeclaration<?> member, int start) {
        if (!(member instanceof NodeWithAnnotations<?> annotated) || annotated.getAnnotations().isEmpty()) {
            return null;
        }
        int annotationsEnd = annotated.getAnnotations().stream().filter(annotation -> annotation.getRange().isPresent())
            .mapToInt(annotation -> lines.endOffset(annotation.getRange().get())).max().orElse(-1);
        if (annotationsEnd < 0) {
            return null;
        }
        int declarationStart = firstTokenAfter(annotationsEnd);
        String header = source.substring(start, declarationStart);
        return header.contains("//") || header.contains("/*") ? header : null;
    }

    /** The offset of the first character after {@code from} that is neither whitespace nor part of a comment. */
    private int firstTokenAfter(int from) {
        int i = from;
        while (i < source.length()) {
            if (Character.isWhitespace(source.charAt(i))) {
                i++;
            } else if (source.startsWith("//", i)) {
                int newline = source.indexOf('\n', i);
                i = newline < 0 ? source.length() : newline + 1;
            } else if (source.startsWith("/*", i)) {
                int close = source.indexOf("*/", i + 2);
                i = close < 0 ? source.length() : close + 2;
            } else {
                break;
            }
        }
        return i;
    }

    private Optional<int[]> spanOf(BodyDeclaration<?> member) {
        if (member.getRange().isEmpty()) {
            return Optional.empty();
        }
        int start = lines.startOffset(member.getRange().get());
        int end = PayloadText.endOfTrailingLineComment(source, lines.endOffset(member.getRange().get()));
        Optional<Comment> comment = member.getComment();
        if (comment.isPresent() && comment.get().getRange().isPresent()) {
            start = Math.min(start, lines.startOffset(comment.get().getRange().get()));
        }
        return Optional.of(new int[] {start, end});
    }

    /**
     * The offset of the body's opening brace: the first {@code '{'} after the type's name that is
     * not inside parentheses (record components, annotation arguments) or a string literal.
     */
    static int bodyOpenAfter(String source, int from) {
        int parentheses = 0;
        for (int i = from; i < source.length(); i++) {
            char c = source.charAt(i);
            if (c == '"' || c == '\'') {
                i = endOfLiteral(source, i);
            } else if (c == '(') {
                parentheses++;
            } else if (c == ')') {
                parentheses--;
            } else if (c == '{' && parentheses == 0) {
                return i;
            }
        }
        return -1;
    }

    private static int endOfLiteral(String text, int open) {
        char quote = text.charAt(open);
        for (int i = open + 1; i < text.length(); i++) {
            if (text.charAt(i) == '\\') {
                i++;
            } else if (text.charAt(i) == quote) {
                return i;
            }
        }
        return text.length() - 1;
    }

    /** Everything about a type's header that the weave can change, as one comparable string. */
    static String signatureOf(TypeDeclaration<?> type) {
        StringBuilder signature = new StringBuilder();
        signature.append(type.getModifiers()).append('|').append(type.getAnnotations()).append('|')
            .append(type.getClass().getSimpleName()).append('|').append(type.getNameAsString());
        if (type instanceof ClassOrInterfaceDeclaration declared) {
            signature.append('|').append(declared.isInterface()).append(declared.getTypeParameters())
                .append(declared.getExtendedTypes()).append(declared.getImplementedTypes())
                .append(declared.getPermittedTypes());
        } else if (type instanceof EnumDeclaration enumType) {
            signature.append('|').append(enumType.getImplementedTypes());
        } else if (type instanceof RecordDeclaration record) {
            signature.append('|').append(record.getTypeParameters()).append(record.getParameters())
                .append(record.getImplementedTypes());
        }
        return signature.toString();
    }
}
