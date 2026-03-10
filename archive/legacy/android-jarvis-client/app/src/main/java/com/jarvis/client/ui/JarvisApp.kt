package com.jarvis.client.ui

import androidx.compose.animation.*
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Chat
import androidx.compose.material.icons.automirrored.outlined.Chat
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.navigation.NavDestination.Companion.hierarchy
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.jarvis.client.ui.screens.*
import com.jarvis.client.ui.theme.*
import com.jarvis.client.ui.viewmodel.AuthViewModel

sealed class Screen(
    val route: String,
    val title: String,
    val selectedIcon: ImageVector,
    val unselectedIcon: ImageVector
) {
    object Chat : Screen("chat", "Chat", Icons.AutoMirrored.Filled.Chat, Icons.AutoMirrored.Outlined.Chat)
    object Voice : Screen("voice", "Voice", Icons.Filled.Mic, Icons.Outlined.Mic)
    object Activity : Screen("activity", "Activity", Icons.Filled.Assessment, Icons.Outlined.Assessment)
    object Finance : Screen("finance", "Finance", Icons.Filled.AccountBalanceWallet, Icons.Filled.AccountBalanceWallet)
    object Workflows : Screen("workflows", "Flows", Icons.Filled.AutoAwesome, Icons.Filled.AutoAwesome)
    object Settings : Screen("settings", "Settings", Icons.Filled.Settings, Icons.Outlined.Settings)
}

val bottomNavItems = listOf(
    Screen.Chat,
    Screen.Voice,
    Screen.Activity,
    Screen.Finance,
    Screen.Workflows,
    Screen.Settings
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun JarvisApp() {
    val navController = rememberNavController()
    val authViewModel: AuthViewModel = hiltViewModel()
    val authState by authViewModel.authState.collectAsState()
    val isLocked by authViewModel.isLocked.collectAsState()
    
    LaunchedEffect(Unit) {
        authViewModel.checkAuthStatus()
    }
    
    when {
        authState.isLoading -> {
            LoadingScreen()
        }
        authState.requiresAuth && !authState.isAuthenticated -> {
            AuthScreen(authViewModel)
        }
        isLocked -> {
            LockScreen(authViewModel)
        }
        else -> {
            Scaffold(
                containerColor = DeepBlack,
                bottomBar = {
                    NavigationBar(
                        containerColor = SurfaceDark,
                        contentColor = TextPrimary
                    ) {
                        val navBackStackEntry by navController.currentBackStackEntryAsState()
                        val currentDestination = navBackStackEntry?.destination
                        
                        bottomNavItems.forEach { screen ->
                            val selected = currentDestination?.hierarchy?.any { 
                                it.route == screen.route 
                            } == true
                            
                            NavigationBarItem(
                                icon = {
                                    Icon(
                                        imageVector = if (selected) screen.selectedIcon else screen.unselectedIcon,
                                        contentDescription = screen.title
                                    )
                                },
                                label = { Text(screen.title) },
                                alwaysShowLabel = false,
                                selected = selected,
                                onClick = {
                                    navController.navigate(screen.route) {
                                        popUpTo(navController.graph.findStartDestination().id) {
                                            saveState = true
                                        }
                                        launchSingleTop = true
                                        restoreState = true
                                    }
                                },
                                colors = NavigationBarItemDefaults.colors(
                                    selectedIconColor = PrimaryPurple,
                                    selectedTextColor = PrimaryPurple,
                                    unselectedIconColor = TextSecondary,
                                    unselectedTextColor = TextSecondary,
                                    indicatorColor = PrimaryPurple.copy(alpha = 0.2f)
                                )
                            )
                        }
                    }
                }
            ) { paddingValues ->
                NavHost(
                    navController = navController,
                    startDestination = Screen.Chat.route,
                    modifier = Modifier.padding(paddingValues)
                ) {
                    composable(Screen.Chat.route) {
                        ChatScreen()
                    }
                    composable(Screen.Voice.route) {
                        VoiceScreen()
                    }
                    composable(Screen.Activity.route) {
                        ActivityScreen()
                    }
                    composable(Screen.Finance.route) {
                        FinanceScreen()
                    }
                    composable(Screen.Workflows.route) {
                        WorkflowsScreen()
                    }
                    composable(Screen.Settings.route) {
                        SettingsScreen()
                    }
                }
            }
        }
    }
}

@Composable
fun LoadingScreen() {
    Box(
        modifier = Modifier.fillMaxSize(),
        contentAlignment = androidx.compose.ui.Alignment.Center
    ) {
        Text(
            text = "Loading J.A.R.V.I.S...",
            style = MaterialTheme.typography.titleMedium,
            color = PrimaryPurple
        )
    }
}
