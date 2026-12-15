package com.capo.ast_weaver_java.services.weave;

import java.io.IOException;
import java.nio.file.FileSystems;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.nio.file.attribute.UserPrincipal;

/**
 * Everything the weaver touches OUTSIDE the target file, in one place, so the defaults can be
 * side-effect free and safe on shared hosts:
 *
 * @param lockDirectory   where per-file lock files live; defaults to a directory of the CURRENT
 *                        USER under the temp dir, created {@code 0700} and refused if it is a
 *                        symlink or belongs to someone else
 * @param corpusDirectory where payload-caused failures are copied for later replay; {@code null}
 *                        (the default) writes nothing
 * @param corpusMaxFiles  cap on the corpus: the oldest samples are deleted beyond it
 * @param release         {@code javac --release} level the gate compiles at (e.g. {@code "17"});
 *                        {@code null} = the running JDK's level
 */
public record Environment(Path lockDirectory, Path corpusDirectory, int corpusMaxFiles, String release) {

    public static final int DEFAULT_CORPUS_MAX_FILES = 100;

    public static final Environment DEFAULT = new Environment(null, null, 0, null);

    public Environment {
        lockDirectory = lockDirectory == null ? defaultLockDirectory() : lockDirectory;
        corpusMaxFiles = corpusMaxFiles <= 0 ? DEFAULT_CORPUS_MAX_FILES : corpusMaxFiles;
        if (release != null) {
            release = release.trim();
            int level;
            try {
                level = Integer.parseInt(release);
            } catch (NumberFormatException notANumber) {
                throw new IllegalArgumentException("release must be a Java feature version such as 11 or 21: "
                    + release);
            }
            if (level < 8 || level > 99) {
                throw new IllegalArgumentException("release must be between 8 and 99: " + release);
            }
        }
    }

    public Environment withLockDirectory(Path directory) {
        return new Environment(directory, corpusDirectory, corpusMaxFiles, release);
    }

    public Environment withCorpus(Path directory, int maxFiles) {
        return new Environment(lockDirectory, directory, maxFiles, release);
    }

    public Environment withRelease(String level) {
        return new Environment(lockDirectory, corpusDirectory, corpusMaxFiles, level);
    }

    static Path defaultLockDirectory() {
        String user = System.getProperty("user.name", "user").replaceAll("[^A-Za-z0-9_.-]", "_");
        return Path.of(System.getProperty("java.io.tmpdir"), "code-weaver-" + user);
    }

    /** The lock directory, created {@code 0700} when missing and verified when present (owner, not a symlink, mode). */
    Path preparedLockDirectory() throws IOException {
        Path directory = lockDirectory;
        boolean posix = FileSystems.getDefault().supportedFileAttributeViews().contains("posix");
        if (!Files.exists(directory, LinkOption.NOFOLLOW_LINKS)) {
            if (posix) {
                Files.createDirectories(directory, java.nio.file.attribute.PosixFilePermissions
                    .asFileAttribute(PosixFilePermissions.fromString("rwx------")));
            } else {
                Files.createDirectories(directory);
            }
        }
        if (Files.isSymbolicLink(directory) || !Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)) {
            throw new WeaveException(ErrorCode.IO_ERROR, "Lock directory is not a plain directory (symlink or file): "
                + directory);
        }
        if (posix) {
            UserPrincipal me = FileSystems.getDefault().getUserPrincipalLookupService()
                .lookupPrincipalByName(System.getProperty("user.name"));
            if (!Files.getOwner(directory, LinkOption.NOFOLLOW_LINKS).equals(me)) {
                throw new WeaveException(ErrorCode.IO_ERROR, "Lock directory belongs to another user: " + directory
                    + " (use a directory of your own via the environment)");
            }
            if (!PosixFilePermissions.toString(Files.getPosixFilePermissions(directory, LinkOption.NOFOLLOW_LINKS))
                    .equals("rwx------")) {
                Files.setPosixFilePermissions(directory, PosixFilePermissions.fromString("rwx------"));
            }
        }
        return directory;
    }
}
