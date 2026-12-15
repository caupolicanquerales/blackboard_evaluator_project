package com.capo.ast_weaver_java.services.weave;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.AtomicMoveNotSupportedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.attribute.PosixFilePermission;
import java.nio.file.attribute.PosixFileAttributeView;
import java.util.Set;

/**
 * Writes a source file so that readers never see a half-written file and the file keeps its
 * identity: the target is resolved through symlinks first (the link keeps pointing at the
 * updated file), and the temp file inherits the original's POSIX permissions before it is
 * moved into place.
 */
public final class AtomicWriter {

    private AtomicWriter() {
    }

    /** Writes {@code rendered} (dressed in the file's {@link FileStyle}); returns whether the bytes changed. */
    public static boolean writeIfChanged(Path targetPath, String rendered) throws IOException {
        Path target = realTarget(targetPath);
        boolean exists = Files.isRegularFile(target);
        String previous = exists ? FileStyle.readUtf8(target) : null;
        String content = FileStyle.restore(rendered, previous);
        if (content.equals(previous)) {
            return false;
        }
        Path parent = target.getParent();
        Files.createDirectories(parent);
        Path temp = Files.createTempFile(parent, "." + target.getFileName() + ".", ".tmp");
        try {
            Files.writeString(temp, content, StandardCharsets.UTF_8);
            if (exists) {
                copyPermissions(target, temp);
            } else {
                applyDefaultPermissions(temp);
            }
            try {
                Files.move(temp, target, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
            } catch (AtomicMoveNotSupportedException unsupported) {
                Files.move(temp, target, StandardCopyOption.REPLACE_EXISTING);
            }
        } finally {
            Files.deleteIfExists(temp);
        }
        return true;
    }

    /** The path the bytes must land on: a symlink resolves to its final target, even a dangling one. */
    static Path realTarget(Path targetPath) throws IOException {
        Path target = targetPath.toAbsolutePath().normalize();
        if (Files.exists(target)) {
            return target.toRealPath();
        }
        if (Files.isSymbolicLink(target)) {
            Path link = Files.readSymbolicLink(target);
            return realParent(target.getParent()).resolve(link).normalize();
        }
        return realParent(target.getParent()).resolve(target.getFileName());
    }

    /** The parent directory with its symlinks resolved when it exists (a missing one is kept as written). */
    private static Path realParent(Path parent) throws IOException {
        return parent != null && Files.exists(parent) ? parent.toRealPath() : parent;
    }

    private static void copyPermissions(Path from, Path to) throws IOException {
        PosixFileAttributeView view = Files.getFileAttributeView(from, PosixFileAttributeView.class);
        if (view != null) {
            Set<PosixFilePermission> permissions = view.readAttributes().permissions();
            Files.setPosixFilePermissions(to, permissions);
        }
    }

    /** A new source file gets the umask-style default (rw-r--r--), not the temp file's owner-only mode. */
    private static void applyDefaultPermissions(Path temp) throws IOException {
        PosixFileAttributeView view = Files.getFileAttributeView(temp, PosixFileAttributeView.class);
        if (view != null) {
            Files.setPosixFilePermissions(temp, java.nio.file.attribute.PosixFilePermissions.fromString("rw-r--r--"));
        }
    }
}
