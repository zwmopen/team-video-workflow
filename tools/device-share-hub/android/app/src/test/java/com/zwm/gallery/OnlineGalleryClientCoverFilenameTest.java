package com.zwm.gallery;

import org.junit.Test;

import static org.junit.Assert.assertEquals;

public class OnlineGalleryClientCoverFilenameTest {
    @Test
    public void normalizeCoverFilenameHandlesRelativePathsAndRejectsTraversal() {
        assertEquals("P2.png", OnlineGalleryClient.normalizeCoverFilename("P2.png"));
        assertEquals("P2.png", OnlineGalleryClient.normalizeCoverFilename("ZZ_视频多封面验收/测试多封面视频/P2.png"));
        assertEquals("P2.JPG", OnlineGalleryClient.normalizeCoverFilename("ZZ_视频多封面验收\\测试多封面视频\\P2.JPG"));
        assertEquals("P1.webp", OnlineGalleryClient.normalizeCoverFilename("视频测试/桐庐团建.../P1.webp"));
        assertEquals("cover.jpeg", OnlineGalleryClient.normalizeCoverFilename("  dir/sub/cover.jpeg  "));

        assertEquals("", OnlineGalleryClient.normalizeCoverFilename("../../etc/passwd.png"));
        assertEquals("", OnlineGalleryClient.normalizeCoverFilename("a/../P1.png"));
        assertEquals("", OnlineGalleryClient.normalizeCoverFilename("C:\\Windows\\P1.png"));
        assertEquals("", OnlineGalleryClient.normalizeCoverFilename("http://evil/P1.png"));
        assertEquals("", OnlineGalleryClient.normalizeCoverFilename("P1..png"));
        assertEquals("", OnlineGalleryClient.normalizeCoverFilename("a/b/test.mp4"));
        assertEquals("", OnlineGalleryClient.normalizeCoverFilename("a/b/"));
        assertEquals("", OnlineGalleryClient.normalizeCoverFilename("a/\0P1.png"));
        assertEquals("", OnlineGalleryClient.normalizeCoverFilename(null));
        assertEquals("", OnlineGalleryClient.normalizeCoverFilename(""));
        assertEquals("", OnlineGalleryClient.normalizeCoverFilename("   "));
    }
}
