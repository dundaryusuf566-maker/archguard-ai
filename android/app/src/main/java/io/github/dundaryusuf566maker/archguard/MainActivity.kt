package io.github.dundaryusuf566maker.archguard

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.mutableStateOf
import androidx.core.content.IntentCompat
import java.io.File

/**
 * ArchGuard Viewer: opens ArchGuard JSON reports (archguard.py --json-out, a CI artifact, a file
 * shared from mail or chat) and shows the result, contract findings, architecture violations and
 * team priorities. Read-only: it changes nothing and has no network permission.
 */
class MainActivity : ComponentActivity() {
    private val incoming: MutableState<Uri?> = mutableStateOf(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val store = ReportStore(File(filesDir, "reports"))
        if (savedInstanceState == null) incoming.value = sharedUri(intent)
        setContent {
            ArchGuardTheme {
                ViewerApp(
                    store = store,
                    incoming = incoming,
                    displayName = ::displayName,
                    openStream = { uri -> contentResolver.openInputStream(uri) },
                    openAsset = { name -> assets.open(name) },
                )
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        incoming.value = sharedUri(intent)
    }

    private fun sharedUri(intent: Intent?): Uri? = when (intent?.action) {
        Intent.ACTION_VIEW -> intent.data
        Intent.ACTION_SEND -> IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)
        else -> null
    }

    private fun displayName(uri: Uri): String {
        val fromProvider = try {
            contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { cursor ->
                if (cursor.moveToFirst()) cursor.getString(0) else null
            }
        } catch (error: Exception) {
            null
        }
        return fromProvider ?: uri.lastPathSegment?.substringAfterLast('/') ?: "report.json"
    }
}
