package io.github.dundaryusuf566maker.archguard

import android.graphics.Bitmap
import android.graphics.Canvas
import android.net.Uri
import androidx.activity.ComponentActivity
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasScrollToNodeAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollToIndex
import androidx.compose.ui.test.performScrollToNode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/**
 * Walks through the viewer the way a person would (Tur 7) and keeps a picture of every screen in
 * build/outputs/screenshots: English and Turkish, light and dark, and larger text. The pictures are a CI
 * artifact (android-screenshots) for review and for the demo video; the assertions make sure each screen
 * shows the storefront report's findings and teams rather than an error.
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w411dp-h891dp-xxhdpi")
class ScreenshotTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    @get:Rule
    val temporary = TemporaryFolder()

    private val out = File("build/outputs/screenshots").apply { mkdirs() }
    private val context get() = RuntimeEnvironment.getApplication()

    /** Draws the whole window into a bitmap (software drawing; Robolectric has no PixelCopy surface to wait for). */
    private fun shoot(name: String) {
        compose.waitForIdle()
        compose.runOnUiThread {
            val view = compose.activity.window.decorView
            val bitmap = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
            view.draw(Canvas(bitmap))
            File(out, "$name.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
    }

    private fun tour(prefix: String) {
        val store = ReportStore(temporary.newFolder("reports"))
        compose.setContent {
            ArchGuardTheme {
                ViewerApp(
                    store = store,
                    incoming = remember { mutableStateOf<Uri?>(null) },
                    displayName = { "report.json" },
                    openStream = { null },
                    openAsset = { name -> File("src/main/assets/$name").inputStream() },
                )
            }
        }
        shoot("$prefix-1-home")

        compose.onNodeWithText(context.getString(R.string.open_samples)).performClick()
        val findings = context.getString(R.string.section_findings)
        compose.waitUntil(15_000) {
            compose.onAllNodesWithText(findings).fetchSemanticsNodes().isNotEmpty()
        }
        assertEquals(5, store.list().size)
        assertEquals("storefront.json", store.list().first().name)
        shoot("$prefix-2-report")

        val list = compose.onNode(hasScrollToNodeAction() and !hasAnyAncestor(hasScrollToNodeAction()))
        // The section chips sit in a horizontal lazy row; with large text a chip can start off screen.
        val chips = compose.onNode(hasScrollToNodeAction() and hasAnyAncestor(hasScrollToNodeAction()))
        fun chip(label: String) {
            chips.performScrollToNode(hasText(label))
            compose.onNode(hasText(label) and hasClickAction()).performClick()
        }
        chip(findings)
        list.performScrollToNode(hasText("totalAmount", substring = true))
        shoot("$prefix-3-findings")

        // The section chips scrolled out of the lazy list (and out of the semantics tree): bring them back first.
        list.performScrollToIndex(1)
        chip(context.getString(R.string.section_teams))
        list.performScrollToNode(hasText("Growth", substring = true))
        assertTrue(compose.onAllNodesWithText("Finance", substring = true).fetchSemanticsNodes().isNotEmpty())
        shoot("$prefix-4-teams")

        compose.onNodeWithContentDescription(context.getString(R.string.back)).performClick()
        val samples = context.getString(R.string.open_samples)
        compose.waitUntil(15_000) { compose.onAllNodesWithText(samples).fetchSemanticsNodes().isNotEmpty() }
        // The home list is lazy too: with large text the last report starts below the screen.
        compose.onNode(hasScrollToNodeAction()).performScrollToNode(hasText("dynamic-topics.json"))
        shoot("$prefix-5-saved")
    }

    @Test
    fun englishLight() = tour("en-light")

    @Test
    @Config(qualifiers = "+night")
    fun englishDark() = tour("en-dark")

    @Test
    @Config(qualifiers = "tr-rTR-w411dp-h891dp-xxhdpi")
    fun turkishLight() = tour("tr-light")

    @Test
    fun englishLargeText() {
        RuntimeEnvironment.setFontScale(1.5f)
        tour("en-large-text")
    }
}
