/**
 * Internal pipeline services for {@link com.capo.ast_weaver_java.services.JavaASTWeaver}.
 *
 * <p>Every input channel ({@code operations[]}, {@code members[]}, {@code declarations[]} and the
 * legacy {@code method}/{@code signature}/{@code body}) is normalized into ONE ordered list of typed
 * {@link com.capo.ast_weaver_java.services.weave.Operation}s that a single
 * {@link com.capo.ast_weaver_java.services.weave.OperationExecutor} runs. The stages, each with one
 * reason to change:
 * <ol>
 *   <li>{@link com.capo.ast_weaver_java.services.weave.Preflight} /
 *       {@link com.capo.ast_weaver_java.services.weave.PayloadNames} - every pre-I/O check and the
 *       kind / type-path / package coordinates, reported as one {@code PAYLOAD_INVALID}.</li>
 *   <li>{@link com.capo.ast_weaver_java.services.weave.TypeSkeletons} /
 *       {@link com.capo.ast_weaver_java.services.weave.SourceFiles} - the AST shell of a new file, or
 *       load + range-render + gate + atomic write of an existing one.</li>
 *   <li>{@link com.capo.ast_weaver_java.services.weave.PayloadParser} - the grammar gateway: the only
 *       class that touches JavaParser's facade, home of the member-context ladder.</li>
 *   <li>{@link com.capo.ast_weaver_java.services.weave.Operation} /
 *       {@link com.capo.ast_weaver_java.services.weave.OperationExecutor} - the typed step model
 *       (ADD/PATCH/REPLACE/REMOVE/RENAME) and its single runner; REMOVE/RENAME resolve targets in the
 *       owner, then its nested types, and reach record header components.</li>
 *   <li>{@link com.capo.ast_weaver_java.services.weave.ImportWeaver},
 *       {@link com.capo.ast_weaver_java.services.weave.SuperTypeWeaver},
 *       {@link com.capo.ast_weaver_java.services.weave.AnnotationWeaver},
 *       {@link com.capo.ast_weaver_java.services.weave.DeclarationWeaver},
 *       {@link com.capo.ast_weaver_java.services.weave.MemberWeaver},
 *       {@link com.capo.ast_weaver_java.services.weave.NodeMerger},
 *       {@link com.capo.ast_weaver_java.services.weave.LegacyPayloadAdapter} - merge each payload
 *       section into the owner AST by identity, honoring the operation mode on every rung.</li>
 *   <li>{@link com.capo.ast_weaver_java.services.weave.Identity} /
 *       {@link com.capo.ast_weaver_java.services.weave.TypeDeclarations} - AST-level identity (type
 *       keys, callable erasure, a total member-key registry) and structural views.</li>
 *   <li>{@link com.capo.ast_weaver_java.services.weave.FileSnapshot} /
 *       {@link com.capo.ast_weaver_java.services.weave.RangeRenderer} /
 *       {@link com.capo.ast_weaver_java.services.weave.PayloadText} - rewrite only the text ranges
 *       that changed (a RENAME edits just the identifier), keeping every other byte identical.</li>
 *   <li>{@link com.capo.ast_weaver_java.services.weave.SemanticFixups} - JLS rules the payloads
 *       routinely violate, normalized as AST operations and reported in {@code appliedFixups[]}.</li>
 *   <li>{@link com.capo.ast_weaver_java.services.weave.SyntaxGate} /
 *       {@link com.capo.ast_weaver_java.services.weave.GateReport} - the JDK compiler's own verdict,
 *       classified by phase and code; only findings the weave introduced fail (structural, semantic
 *       and import clashes alike), pre-existing ones warn.</li>
 *   <li>{@link com.capo.ast_weaver_java.services.weave.Environment} /
 *       {@link com.capo.ast_weaver_java.services.weave.AtomicWriter} /
 *       {@link com.capo.ast_weaver_java.services.weave.FileStyle} - everything outside the target
 *       (per-user lock dir, opt-in corpus, release level) and the byte-level write conventions.</li>
 * </ol>
 *
 * <p>Language knowledge is confined to {@code PayloadParser} (contexts in which text may parse),
 * {@code Identity} (what makes two members the same member), {@code NodeMerger} (how a partial
 * declaration lands), {@code SemanticFixups} (JLS rules) and {@code SyntaxGate} (the compiler's
 * codes). A future payload incident becomes a regression test against one of these services - not a
 * new patch across the orchestrator.
 */
package com.capo.ast_weaver_java.services.weave;
