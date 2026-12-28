package com.capo.ast_weaver_java.services.weave;

import com.github.javaparser.ast.Node;
import com.github.javaparser.ast.expr.AnnotationExpr;
import com.github.javaparser.ast.expr.Expression;
import com.github.javaparser.ast.expr.NormalAnnotationExpr;
import com.github.javaparser.ast.expr.SingleMemberAnnotationExpr;
import com.github.javaparser.ast.nodeTypes.NodeWithAnnotations;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Applies the payload's framework annotations ({@code @RestController},
 * {@code @PostMapping("/ingress")}) to a node. Identity is the annotation's type name (a simple
 * spelling matches a qualified one) plus its arguments, so re-weaving stays idempotent.
 */
public final class AnnotationWeaver {

    private AnnotationWeaver() {
    }

    public static boolean applyAll(Node target, List<String> annotations, PayloadParser parser) {
        if (!(target instanceof NodeWithAnnotations<?> holder)) {
            return false;
        }
        List<AnnotationExpr> stated = new ArrayList<>();
        for (String raw : annotations) {
            if (raw == null || raw.isBlank()) {
                continue;
            }
            String text = raw.trim();
            if (text.startsWith("@")) {
                text = text.substring(1);
            }
            try {
                stated.add(parser.annotation(text));
            } catch (RuntimeException ex) {
                throw new PayloadException("Payload annotation does not parse: " + raw
                    + " (" + ParseErrors.summary(ex.getMessage()) + ")", ex);
            }
        }
        return merge(holder, stated);
    }

    /**
     * Stated wins, omitted survives. An identical annotation is left alone, and so is an existing one
     * the payload merely names (no arguments). Stated arguments update the single existing annotation
     * of that name; several of one name (repeatable) are only ever added, never removed.
     */
    static boolean merge(NodeWithAnnotations<?> holder, List<AnnotationExpr> stated) {
        boolean changed = false;
        for (AnnotationExpr wanted : stated) {
            List<AnnotationExpr> existing = holder.getAnnotations().stream()
                .filter(annotation -> sameType(annotation, wanted)).toList();
            if (existing.stream().anyMatch(annotation -> arguments(annotation).equals(arguments(wanted)))
                    || !existing.isEmpty() && arguments(wanted).isEmpty()) {
                continue;
            }
            boolean single = stated.stream().filter(annotation -> sameType(annotation, wanted)).count() == 1;
            if (single && existing.size() == 1) {
                holder.getAnnotations().replace(existing.get(0), wanted.clone());
            } else {
                holder.addAnnotation(wanted.clone());
            }
            changed = true;
        }
        return changed;
    }

    /** Simple names agree with any spelling of them; two different qualifications are two types. */
    private static boolean sameType(AnnotationExpr left, AnnotationExpr right) {
        return left.getName().getIdentifier().equals(right.getName().getIdentifier())
            && (left.getName().getQualifier().isEmpty() || right.getName().getQualifier().isEmpty()
                || left.getNameAsString().equals(right.getNameAsString()));
    }

    /** {@code @A("x")} and {@code @A(value = "x")} state the same arguments. */
    private static Map<String, Expression> arguments(AnnotationExpr annotation) {
        Map<String, Expression> arguments = new LinkedHashMap<>();
        if (annotation instanceof SingleMemberAnnotationExpr single) {
            arguments.put("value", single.getMemberValue());
        } else if (annotation instanceof NormalAnnotationExpr normal) {
            normal.getPairs().forEach(pair -> arguments.put(pair.getNameAsString(), pair.getValue()));
        }
        return arguments;
    }
}
