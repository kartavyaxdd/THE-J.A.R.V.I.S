package com.jarvis.client.ui.screens

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.*
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.hilt.navigation.compose.hiltViewModel
import com.jarvis.client.ui.theme.*
import com.jarvis.client.ui.viewmodel.VoiceViewModel
import kotlin.math.PI
import kotlin.math.sin

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun VoiceScreen(
    viewModel: VoiceViewModel = hiltViewModel()
) {
    val uiState by viewModel.uiState.collectAsState()
    val context = LocalContext.current
    
    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        viewModel.setPermissionGranted(granted)
        if (granted) {
            viewModel.toggleVoice()
        }
    }

    LaunchedEffect(context) {
        val granted = ContextCompat.checkSelfPermission(
            context,
            Manifest.permission.RECORD_AUDIO
        ) == PackageManager.PERMISSION_GRANTED
        viewModel.setPermissionGranted(granted)
    }
    
    Scaffold(
        containerColor = DeepBlack,
        topBar = {
            TopAppBar(
                title = { Text("Voice Mode", color = TextPrimary) },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = SurfaceDark
                ),
                actions = {
                    // Connection status
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.padding(end = 16.dp)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(8.dp)
                                .clip(CircleShape)
                                .background(if (uiState.isConnected) TealSuccess else ErrorRed)
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = if (uiState.isConnected) "Connected" else "Disconnected",
                            style = MaterialTheme.typography.bodySmall,
                            color = TextSecondary
                        )
                    }
                }
            )
        }
    ) { paddingValues ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues),
            contentAlignment = Alignment.Center
        ) {
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(32.dp)
            ) {
                // Status text
                Text(
                    text = when {
                        uiState.isListening -> "Listening..."
                        uiState.isSpeaking -> "Speaking..."
                        uiState.voicePhase == "processing" -> "Processing..."
                        uiState.isActive -> "Ready"
                        else -> "Tap to start"
                    },
                    style = MaterialTheme.typography.headlineSmall,
                    color = TextSecondary
                )

                Text(
                    text = uiState.statusMessage,
                    style = MaterialTheme.typography.bodyMedium,
                    color = CyanAccent
                )

                if (uiState.playbackQueueDepth > 0 || !uiState.lastPlaybackError.isNullOrBlank()) {
                    Surface(
                        color = GlassWhite,
                        shape = MaterialTheme.shapes.medium,
                        modifier = Modifier
                            .padding(horizontal = 32.dp)
                            .fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.padding(14.dp)) {
                            Text(
                                text = "Voice playback",
                                style = MaterialTheme.typography.labelSmall,
                                color = TextTertiary
                            )
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = "Queue: ${uiState.playbackQueueDepth}",
                                style = MaterialTheme.typography.bodySmall,
                                color = TextSecondary
                            )
                            if (!uiState.lastPlaybackError.isNullOrBlank()) {
                                Spacer(modifier = Modifier.height(4.dp))
                                Text(
                                    text = uiState.lastPlaybackError!!,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = AmberWarning
                                )
                            }
                        }
                    }
                }

                if (!uiState.error.isNullOrBlank()) {
                    Surface(
                        color = ErrorRed.copy(alpha = 0.18f),
                        shape = MaterialTheme.shapes.medium,
                        modifier = Modifier
                            .padding(horizontal = 32.dp)
                            .fillMaxWidth()
                    ) {
                        Text(
                            text = uiState.error!!,
                            modifier = Modifier.padding(14.dp),
                            style = MaterialTheme.typography.bodySmall,
                            color = ErrorRed
                        )
                    }
                }
                
                // Main mic button with animation
                Box(contentAlignment = Alignment.Center) {
                    // Outer pulse ring
                    if (uiState.isListening) {
                        PulseRing()
                    }
                    
                    // Waveform ring
                    if (uiState.isActive) {
                        WaveformRing(
                            modifier = Modifier.size(200.dp),
                            isActive = uiState.isListening,
                            amplitude = uiState.audioLevel
                        )
                    }
                    
                    // Mic button
                    val scale by animateFloatAsState(
                        targetValue = if (uiState.isListening) 1.1f else 1f,
                        animationSpec = spring(
                            dampingRatio = Spring.DampingRatioMediumBouncy,
                            stiffness = Spring.StiffnessLow
                        ),
                        label = "micScale"
                    )
                    
                    FloatingActionButton(
                        onClick = {
                            if (!uiState.hasPermission) {
                                permissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                            } else {
                                viewModel.toggleVoice()
                            }
                        },
                        modifier = Modifier
                            .size(120.dp)
                            .scale(scale),
                        containerColor = if (uiState.isActive) PrimaryPurple else SurfaceVariant,
                        contentColor = TextPrimary,
                        shape = CircleShape
                    ) {
                        Icon(
                            imageVector = if (uiState.isActive) Icons.Default.Mic else Icons.Default.MicOff,
                            contentDescription = "Voice",
                            modifier = Modifier.size(48.dp)
                        )
                    }
                }
                
                // Transcript
                if (uiState.lastTranscript.isNotEmpty()) {
                    Surface(
                        color = GlassWhite,
                        shape = MaterialTheme.shapes.medium,
                        modifier = Modifier
                            .padding(horizontal = 32.dp)
                            .fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.padding(16.dp)) {
                            Text(
                                text = "You said:",
                                style = MaterialTheme.typography.labelSmall,
                                color = TextTertiary
                            )
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = uiState.lastTranscript,
                                style = MaterialTheme.typography.bodyMedium,
                                color = TextPrimary
                            )
                        }
                    }
                }
                
                // Response
                if (uiState.lastResponse.isNotEmpty()) {
                    Surface(
                        color = PrimaryPurple.copy(alpha = 0.2f),
                        shape = MaterialTheme.shapes.medium,
                        modifier = Modifier
                            .padding(horizontal = 32.dp)
                            .fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.padding(16.dp)) {
                            Text(
                                text = "Jarvis:",
                                style = MaterialTheme.typography.labelSmall,
                                color = CyanAccent
                            )
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = uiState.lastResponse,
                                style = MaterialTheme.typography.bodyMedium,
                                color = TextPrimary
                            )
                        }
                    }
                }
                
                // Wake word indicator
                if (uiState.wakeWordEnabled) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Default.RecordVoiceOver,
                            contentDescription = null,
                            tint = TealSuccess,
                            modifier = Modifier.size(16.dp)
                        )
                        Text(
                            text = "Wake word \"Jarvis\" enabled",
                            style = MaterialTheme.typography.bodySmall,
                            color = TealSuccess
                        )
                    }
                }
                
                // Stop button
                if (uiState.isActive) {
                    OutlinedButton(
                        onClick = { viewModel.stopVoice() },
                        colors = ButtonDefaults.outlinedButtonColors(
                            contentColor = ErrorRed
                        ),
                        border = ButtonDefaults.outlinedButtonBorder.copy(
                            brush = Brush.linearGradient(listOf(ErrorRed, ErrorRed))
                        )
                    ) {
                        Icon(
                            imageVector = Icons.Default.Stop,
                            contentDescription = null,
                            modifier = Modifier.size(18.dp)
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text("Stop Voice Mode")
                    }
                }
            }
        }
    }
}

@Composable
fun PulseRing() {
    val infiniteTransition = rememberInfiniteTransition(label = "pulse")
    val scale by infiniteTransition.animateFloat(
        initialValue = 1f,
        targetValue = 1.5f,
        animationSpec = infiniteRepeatable(
            animation = tween(1000, easing = EaseOut),
            repeatMode = RepeatMode.Restart
        ),
        label = "pulseScale"
    )
    val alpha by infiniteTransition.animateFloat(
        initialValue = 0.5f,
        targetValue = 0f,
        animationSpec = infiniteRepeatable(
            animation = tween(1000, easing = EaseOut),
            repeatMode = RepeatMode.Restart
        ),
        label = "pulseAlpha"
    )
    
    Box(
        modifier = Modifier
            .size(160.dp)
            .scale(scale)
            .clip(CircleShape)
            .background(PrimaryPurple.copy(alpha = alpha))
    )
}

@Composable
fun WaveformRing(
    modifier: Modifier = Modifier,
    isActive: Boolean,
    amplitude: Float
) {
    val infiniteTransition = rememberInfiniteTransition(label = "wave")
    val phase by infiniteTransition.animateFloat(
        initialValue = 0f,
        targetValue = 2 * PI.toFloat(),
        animationSpec = infiniteRepeatable(
            animation = tween(2000, easing = LinearEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "wavePhase"
    )
    
    Canvas(modifier = modifier) {
        val centerX = size.width / 2
        val centerY = size.height / 2
        val baseRadius = size.minDimension / 2 - 20.dp.toPx()
        
        for (i in 0 until 360 step 3) {
            val angle = i * PI / 180
            val waveOffset = if (isActive) {
                (sin(angle * 8 + phase) * amplitude * 20.dp.toPx()).toFloat()
            } else {
                (sin(angle * 4 + phase) * 2.dp.toPx()).toFloat()
            }
            val radius = baseRadius + waveOffset
            
            val x = centerX + radius * kotlin.math.cos(angle).toFloat()
            val y = centerY + radius * kotlin.math.sin(angle).toFloat()
            
            drawCircle(
                color = CyanAccent.copy(alpha = 0.6f),
                radius = 2.dp.toPx(),
                center = Offset(x, y)
            )
        }
        
        // Inner ring
        drawCircle(
            color = GlassBorder,
            radius = baseRadius - 10.dp.toPx(),
            center = Offset(centerX, centerY),
            style = Stroke(width = 1.dp.toPx())
        )
    }
}
