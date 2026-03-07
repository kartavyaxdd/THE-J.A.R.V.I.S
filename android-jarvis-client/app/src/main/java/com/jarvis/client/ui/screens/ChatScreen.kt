package com.jarvis.client.ui.screens

import android.content.Intent
import android.net.Uri
import androidx.compose.animation.*
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.jarvis.client.ui.components.GlassCard
import com.jarvis.client.ui.components.MarkdownText
import com.jarvis.client.ui.theme.*
import com.jarvis.client.ui.viewmodel.ChatMessage
import com.jarvis.client.ui.viewmodel.ChatViewModel

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChatScreen(
    viewModel: ChatViewModel = hiltViewModel()
) {
    val uiState by viewModel.uiState.collectAsState()
    val listState = rememberLazyListState()
    val context = LocalContext.current
    var inputText by remember { mutableStateOf(uiState.draftMessage) }
    
    LaunchedEffect(uiState.messages.size) {
        if (uiState.messages.isNotEmpty()) {
            listState.animateScrollToItem(uiState.messages.size - 1)
        }
    }
    
    LaunchedEffect(uiState.draftMessage) {
        inputText = uiState.draftMessage
    }

    LaunchedEffect(uiState.pendingOpenUrl) {
        val url = uiState.pendingOpenUrl ?: return@LaunchedEffect
        runCatching {
            val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url)).apply {
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
            context.startActivity(intent)
        }
        viewModel.consumePendingOpenUrl()
    }
    
    Scaffold(
        containerColor = DeepBlack,
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            text = "J.A.R.V.I.S",
                            style = MaterialTheme.typography.titleLarge,
                            color = TextPrimary
                        )
                        if (uiState.activityMessage != null) {
                            Text(
                                text = uiState.activityMessage!!,
                                style = MaterialTheme.typography.bodySmall,
                                color = CyanAccent
                            )
                        }
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = SurfaceDark
                ),
                actions = {
                    // Agent toggle
                    IconButton(onClick = { viewModel.toggleRealtimeMode() }) {
                        Icon(
                            imageVector = Icons.Default.Bolt,
                            contentDescription = "Agent mode",
                            tint = if (uiState.isRealtime) CyanAccent else TextSecondary
                        )
                    }
                    
                    // New chat
                    IconButton(onClick = { viewModel.newChat() }) {
                        Icon(
                            imageVector = Icons.Default.Add,
                            contentDescription = "New chat",
                            tint = TextSecondary
                        )
                    }
                    
                    // Refresh
                    IconButton(onClick = { viewModel.refresh() }) {
                        Icon(
                            imageVector = Icons.Default.Refresh,
                            contentDescription = "Refresh",
                            tint = TextSecondary
                        )
                    }
                }
            )
        }
    ) { paddingValues ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
        ) {
            // Connection indicator
            AnimatedVisibility(
                visible = !uiState.isConnected && uiState.error != null,
                enter = expandVertically(),
                exit = shrinkVertically()
            ) {
                Surface(
                    color = AmberWarning.copy(alpha = 0.2f),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Row(
                        modifier = Modifier.padding(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.Center
                    ) {
                        Icon(
                            imageVector = Icons.Default.CloudOff,
                            contentDescription = null,
                            tint = AmberWarning,
                            modifier = Modifier.size(16.dp)
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Text(
                            text = uiState.error ?: "Connection lost",
                            style = MaterialTheme.typography.bodySmall,
                            color = AmberWarning
                        )
                        if (uiState.pendingCount > 0) {
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = "• ${uiState.pendingCount} queued",
                                style = MaterialTheme.typography.bodySmall,
                                color = AmberWarning
                            )
                        }
                    }
                }
            }

            if (uiState.sessions.isNotEmpty()) {
                LazyRow(
                    modifier = Modifier.fillMaxWidth(),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(uiState.sessions.take(8), key = { it.sessionId }) { session ->
                        val isSelected = session.sessionId == uiState.currentSessionId
                        AssistChip(
                            onClick = { viewModel.loadChatHistory(session.sessionId) },
                            label = {
                                Text(
                                    text = session.preview.takeIf { it.isNotBlank() } ?: "Untitled chat",
                                    maxLines = 1
                                )
                            },
                            leadingIcon = {
                                Icon(
                                    imageVector = Icons.Default.History,
                                    contentDescription = null,
                                    modifier = Modifier.size(16.dp)
                                )
                            },
                            colors = AssistChipDefaults.assistChipColors(
                                containerColor = if (isSelected) PrimaryPurple.copy(alpha = 0.25f) else GlassWhite,
                                labelColor = TextPrimary,
                                leadingIconContentColor = if (isSelected) CyanAccent else TextSecondary
                            ),
                            border = AssistChipDefaults.assistChipBorder(
                                borderColor = if (isSelected) PrimaryPurple else GlassBorder
                            )
                        )
                    }
                }
            }
            
            // Messages
            LazyColumn(
                state = listState,
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth(),
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                if (uiState.messages.isEmpty() && !uiState.isLoading) {
                    item {
                        EmptyState()
                    }
                }
                
                items(uiState.messages) { message ->
                    MessageBubble(message = message)
                }
                
                if (uiState.isSending && !uiState.isStreaming) {
                    item {
                        ThinkingIndicator()
                    }
                }
            }
            
            // Input bar
            Surface(
                color = SurfaceDark,
                modifier = Modifier.fillMaxWidth()
            ) {
                Row(
                    modifier = Modifier
                        .padding(12.dp)
                        .fillMaxWidth(),
                    verticalAlignment = Alignment.Bottom,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedTextField(
                        value = inputText,
                        onValueChange = { 
                            inputText = it
                            viewModel.updateDraft(it)
                        },
                        placeholder = { 
                            Text(
                                text = if (uiState.isRealtime) "Ask with tools and research..." else "Ask Jarvis...",
                                color = TextTertiary
                            ) 
                        },
                        modifier = Modifier.weight(1f),
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                        keyboardActions = KeyboardActions(
                            onSend = {
                                if (inputText.isNotBlank()) {
                                    viewModel.sendMessage(inputText)
                                    inputText = ""
                                }
                            }
                        ),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = PrimaryPurple,
                            unfocusedBorderColor = GlassBorder,
                            cursorColor = PrimaryPurple
                        ),
                        shape = RoundedCornerShape(24.dp),
                        maxLines = 4
                    )
                    
                    FloatingActionButton(
                        onClick = {
                            if (inputText.isNotBlank()) {
                                viewModel.sendMessage(inputText)
                                inputText = ""
                            }
                        },
                        containerColor = PrimaryPurple,
                        contentColor = TextPrimary,
                        modifier = Modifier.size(48.dp)
                    ) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.Send,
                            contentDescription = "Send"
                        )
                    }
                }
            }
        }
    }
}

@Composable
fun MessageBubble(message: ChatMessage) {
    val isUser = message.role == "user"
    
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (isUser) Arrangement.End else Arrangement.Start
    ) {
        if (!isUser) {
            Box(
                modifier = Modifier
                    .size(32.dp)
                    .clip(CircleShape)
                    .background(
                        Brush.linearGradient(
                            colors = listOf(PrimaryPurple, CyanAccent)
                        )
                    ),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "J",
                    style = MaterialTheme.typography.labelMedium,
                    color = TextPrimary
                )
            }
            Spacer(modifier = Modifier.width(8.dp))
        }
        
        GlassCard(
            modifier = Modifier.widthIn(max = 300.dp),
            backgroundColor = if (isUser) PrimaryPurple.copy(alpha = 0.3f) else GlassWhite
        ) {
            Column(modifier = Modifier.padding(12.dp)) {
                if (isUser) {
                    Text(
                        text = message.content,
                        style = MaterialTheme.typography.bodyMedium,
                        color = TextPrimary
                    )
                } else {
                    MarkdownText(
                        markdown = message.content,
                        color = TextPrimary
                    )
                }
                
                if (message.isStreaming) {
                    Spacer(modifier = Modifier.height(4.dp))
                    LinearProgressIndicator(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(2.dp),
                        color = CyanAccent,
                        trackColor = GlassWhite
                    )
                }
            }
        }
        
        if (isUser) {
            Spacer(modifier = Modifier.width(8.dp))
            Box(
                modifier = Modifier
                    .size(32.dp)
                    .clip(CircleShape)
                    .background(PrimaryPurple),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    imageVector = Icons.Default.Person,
                    contentDescription = null,
                    tint = TextPrimary,
                    modifier = Modifier.size(18.dp)
                )
            }
        }
    }
}

@Composable
fun ThinkingIndicator() {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.Start
    ) {
        Box(
            modifier = Modifier
                .size(32.dp)
                .clip(CircleShape)
                .background(
                    Brush.linearGradient(
                        colors = listOf(PrimaryPurple, CyanAccent)
                    )
                ),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = "J",
                style = MaterialTheme.typography.labelMedium,
                color = TextPrimary
            )
        }
        Spacer(modifier = Modifier.width(8.dp))
        GlassCard(modifier = Modifier.widthIn(max = 120.dp)) {
            Row(
                modifier = Modifier.padding(12.dp),
                horizontalArrangement = Arrangement.spacedBy(4.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                repeat(3) {
                    Box(
                        modifier = Modifier
                            .size(8.dp)
                            .clip(CircleShape)
                            .background(CyanAccent.copy(alpha = 0.85f))
                    )
                }
            }
        }
    }
}

@Composable
fun EmptyState() {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(32.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        Box(
            modifier = Modifier
                .size(80.dp)
                .clip(RoundedCornerShape(20.dp))
                .background(
                    Brush.linearGradient(
                        colors = listOf(PrimaryPurple.copy(alpha = 0.3f), CyanAccent.copy(alpha = 0.3f))
                    )
                ),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = "J",
                style = MaterialTheme.typography.displaySmall,
                color = PrimaryPurple
            )
        }
        
        Text(
            text = "Hello! I'm J.A.R.V.I.S",
            style = MaterialTheme.typography.headlineSmall,
            color = TextPrimary
        )
        
        Text(
            text = "Just A Rather Very Intelligent System\nHow can I assist you today?",
            style = MaterialTheme.typography.bodyMedium,
            color = TextSecondary,
            textAlign = androidx.compose.ui.text.style.TextAlign.Center
        )
    }
}
