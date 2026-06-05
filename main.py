import discord
import json
import os
import asyncio
from typing import Dict

class DiscordSelfbot:
    def __init__(self, config_file='config.json'):
        self.config = self.load_config(config_file)
        self.config_file = config_file
        self.client = discord.Client()
        self.is_cloning = False
        self.channel_map: Dict[int, int] = {}
        self.role_map: Dict[int, int] = {}
        
        self.client.event(self.on_ready)
        self.client.event(self.on_message)
    
    def load_config(self, config_file):
        if os.path.exists(config_file):
            with open(config_file, 'r') as f:
                return json.load(f)
        return {
            "token": "YOUR_DISCORD_TOKEN_HERE",
            "sourceServerId": "YOUR_SOURCE_SERVER_ID_HERE",
            "targetServerId": "YOUR_TARGET_SERVER_ID_HERE",
            "clone": {
                "roles": True,
                "emojis": True,
                "channels": True,
                "messages": True,
                "permissions": True
            }
        }
    
    def save_config(self):
        with open(self.config_file, 'w') as f:
            json.dump(self.config, f, indent=2)
    
    async def on_ready(self):
        print(f"\n✓ Logged in as {self.client.user}")
        print(f"Token: {'✓ Configured' if self.config['token'] != 'YOUR_DISCORD_TOKEN_HERE' else '✗ Not configured'}")
        print(f"Source Server: {self.config['sourceServerId'] or '✗ Not set'}")
        print(f"Target Server: {self.config['targetServerId'] or '✗ Not set'}")
        print("\nCommands:")
        print("- Send: clone <sourceId> <targetId> (to start cloning)")
        print("- Send: status (to check current status)\n")
    
    async def on_message(self, message):
        if message.author != self.client.user:
            return
        
        parts = message.content.split()
        if not parts:
            return
        
        command = parts[0].lower()
        
        if command == 'clone':
            if len(parts) < 3:
                await message.reply('Usage: clone <sourceServerId> <targetServerId>')
                return
            
            try:
                source_id = int(parts[1])
                target_id = int(parts[2])
            except ValueError:
                await message.reply('Invalid server IDs (must be numbers)')
                return
            
            if self.is_cloning:
                await message.reply('Clone already in progress!')
                return
            
            try:
                await self.start_cloning(source_id, target_id, message)
            except Exception as e:
                print(f'Clone error: {e}')
                await message.reply(f'Clone failed: {str(e)}')
        
        elif command == 'status':
            status = 'Cloning in progress...' if self.is_cloning else 'Ready for commands'
            await message.reply(status)
        
        # Forward messages from source to target (only if not cloning)
        if not self.is_cloning and self.config.get('sourceServerId') and self.config.get('targetServerId'):
            if message.guild and str(message.guild.id) == str(self.config['sourceServerId']):
                await self.forward_message(message)
    
    async def cleanup_target_guild(self, target_guild):
        """Delete all existing roles, channels, emojis, and categories from target guild"""
        try:
            print("[CLEANUP] Starting cleanup of target server...")
            
            clone_config = self.config.get('clone', {})
            
            # Delete custom emojis (only if emoji cloning is enabled)
            if clone_config.get('emojis', True):
                try:
                    print("[CLEANUP] Removing emojis...")
                    for emoji in target_guild.emojis:
                        try:
                            await emoji.delete()
                            print(f"  ✓ Deleted emoji: {emoji.name}")
                        except Exception as e:
                            print(f"  ✗ Failed to delete emoji {emoji.name}: {str(e)}")
                except Exception as e:
                    print(f"[CLEANUP EMOJI ERROR] {e}")
            
            # Delete all channels and categories
            try:
                print("[CLEANUP] Removing channels and categories...")
                for channel in list(target_guild.channels):
                    try:
                        await channel.delete()
                        ch_type = "Category" if isinstance(channel, discord.CategoryChannel) else "Channel"
                        print(f"  ✓ Deleted {ch_type}: {channel.name}")
                    except Exception as e:
                        print(f"  ✗ Failed to delete channel {channel.name}: {str(e)}")
            except Exception as e:
                print(f"[CLEANUP CHANNELS ERROR] {e}")
            
            # Delete custom roles (keep default @everyone role)
            try:
                print("[CLEANUP] Removing roles...")
                for role in list(target_guild.roles):
                    if role.managed or role == target_guild.default_role:
                        continue
                    try:
                        await role.delete()
                        print(f"  ✓ Deleted role: {role.name}")
                    except Exception as e:
                        print(f"  ✗ Failed to delete role {role.name}: {str(e)}")
            except Exception as e:
                print(f"[CLEANUP ROLES ERROR] {e}")
            
            print("[CLEANUP] Cleanup completed!")
            await asyncio.sleep(2)  # Wait for cleanup to fully propagate
        except Exception as e:
            print(f"[CLEANUP ERROR] {e}")
    
    async def start_cloning(self, source_id, target_id, status_message):
        self.is_cloning = True
        self.channel_map.clear()
        self.role_map.clear()
        
        try:
            source_guild = self.client.get_guild(source_id)
            target_guild = self.client.get_guild(target_id)
            
            if not source_guild or not target_guild:
                raise ValueError("Source or target guild not found")
            
            print(f"\n[CLONING] Starting clone from {source_guild.name} to {target_guild.name}")
            await status_message.reply("🔄 Starting clone process (clearing existing data first)...")
            
            # Clean up target guild first
            await self.cleanup_target_guild(target_guild)
            
            clone_config = self.config.get('clone', {})
            
            if clone_config.get('roles', True) or clone_config.get('emojis', True) or clone_config.get('channels', True):
                await status_message.reply("📋 Cloning structure (roles, emojis, channels)...")
                if clone_config.get('roles', True):
                    await self.clone_roles(source_guild, target_guild)
                if clone_config.get('emojis', True):
                    await self.clone_emojis(source_guild, target_guild)
                if clone_config.get('channels', True):
                    await self.clone_channels(source_guild, target_guild)
            
            if clone_config.get('messages', True):
                await status_message.reply("💬 Cloning messages...")
                await self.clone_messages(source_guild, target_guild)
            
            if clone_config.get('permissions', True):
                await status_message.reply("🔐 Updating permissions...")
                await self.update_channel_permissions(source_guild, target_guild)
            
            print("[CLONING] Clone completed!")
            await status_message.reply("✅ Clone completed successfully!")
            
            self.config['sourceServerId'] = str(source_id)
            self.config['targetServerId'] = str(target_id)
            self.save_config()
            print("[CONFIG] Updated config with server IDs")
        
        except Exception as e:
            print(f"[ERROR] {e}")
            await status_message.reply(f"❌ Error: {str(e)}")
        finally:
            self.is_cloning = False
    
    async def clone_roles(self, source_guild, target_guild):
        try:
            print("[ROLES] Cloning roles...")
            for role in source_guild.roles:
                if role.managed or role == source_guild.default_role:
                    continue
                
                try:
                    new_role = await target_guild.create_role(
                        name=role.name,
                        color=role.color,
                        permissions=role.permissions,
                        hoist=role.hoist,
                        mentionable=role.mentionable
                    )
                    self.role_map[role.id] = new_role.id
                    print(f"  ✓ Role: {role.name}")
                except Exception as e:
                    print(f"  ✗ Role {role.name}: {str(e)}")
        except Exception as e:
            print(f"[ROLES ERROR] {e}")
    
    async def apply_channel_permissions(self, source_channel, target_channel, target_guild, source_guild):
        """Apply permission overwrites from source channel to target channel"""
        try:
            for target_role in target_guild.roles:
                source_role = discord.utils.find(
                    lambda r: r.name == target_role.name,
                    source_guild.roles
                )
                
                if source_role:
                    source_overwrite = source_channel.overwrites_for(source_role)
                    allow, deny = source_overwrite.pair()
                    
                    if allow.value > 0 or deny.value > 0:
                        try:
                            await target_channel.set_permissions(
                                target_role,
                                allow=allow,
                                deny=deny
                            )
                        except Exception as e:
                            pass
        except Exception as e:
            pass
    
    async def clone_emojis(self, source_guild, target_guild):
        try:
            print("[EMOJIS] Cloning emojis...")
            for emoji in source_guild.emojis:
                try:
                    emoji_bytes = await emoji.read()
                    await target_guild.create_custom_emoji(name=emoji.name, image=emoji_bytes)
                    print(f"  ✓ Emoji: {emoji.name}")
                except Exception as e:
                    print(f"  ✗ Emoji {emoji.name}: {str(e)}")
        except Exception as e:
            print(f"[EMOJIS ERROR] {e}")
    
    async def clone_channels(self, source_guild, target_guild):
        try:
            print("[CHANNELS] Cloning channels and categories...")
            category_map = {}
            
            # Sort categories by position
            categories = sorted(
                [ch for ch in source_guild.channels if isinstance(ch, discord.CategoryChannel)],
                key=lambda x: x.position
            )
            
            # First pass: create categories in order and apply permissions
            for channel in categories:
                try:
                    new_category = await target_guild.create_category(
                        name=channel.name,
                        position=channel.position
                    )
                    category_map[channel.id] = new_category
                    
                    # Apply permissions immediately
                    await self.apply_channel_permissions(channel, new_category, target_guild, source_guild)
                    
                    print(f"  ✓ Category: {channel.name} (position: {channel.position})")
                except Exception as e:
                    print(f"  ✗ Category {channel.name}: {str(e)}")
            
            # Sort channels by position
            text_channels = sorted(
                [ch for ch in source_guild.channels if isinstance(ch, discord.TextChannel)],
                key=lambda x: x.position
            )
            voice_channels = sorted(
                [ch for ch in source_guild.channels if isinstance(ch, discord.VoiceChannel)],
                key=lambda x: x.position
            )
            
            all_channels = text_channels + voice_channels
            
            # Second pass: create channels in order and apply permissions
            for channel in all_channels:
                try:
                    parent = category_map.get(channel.category_id) if channel.category_id else None
                    
                    if isinstance(channel, discord.TextChannel):
                        new_channel = await target_guild.create_text_channel(
                            name=channel.name,
                            topic=channel.topic,
                            category=parent,
                            nsfw=channel.nsfw,
                            slowmode_delay=channel.slowmode_delay,
                            position=channel.position
                        )
                    elif isinstance(channel, discord.VoiceChannel):
                        new_channel = await target_guild.create_voice_channel(
                            name=channel.name,
                            category=parent,
                            bitrate=channel.bitrate,
                            user_limit=channel.user_limit,
                            position=channel.position
                        )
                    else:
                        continue
                    
                    # Apply permissions immediately
                    await self.apply_channel_permissions(channel, new_channel, target_guild, source_guild)
                    
                    self.channel_map[channel.id] = new_channel.id
                    ch_type = "Text" if isinstance(channel, discord.TextChannel) else "Voice"
                    print(f"  ✓ {ch_type} Channel: {channel.name} (position: {channel.position})")
                except Exception as e:
                    print(f"  ✗ Channel {channel.name}: {str(e)}")
        except Exception as e:
            print(f"[CHANNELS ERROR] {e}")
    
    async def clone_messages(self, source_guild, target_guild):
        try:
            print("[MESSAGES] Cloning messages...")
            total_messages = 0
            
            for channel in source_guild.text_channels:
                target_channel_id = self.channel_map.get(channel.id)
                if not target_channel_id:
                    continue
                
                try:
                    target_channel = target_guild.get_channel(target_channel_id)
                    if not target_channel:
                        continue
                    
                    messages = []
                    try:
                        async for msg in channel.history(limit=100):
                            messages.append(msg)
                    except discord.Forbidden:
                        print(f"  ⚠ No permission to read messages in {channel.name}")
                        continue
                    
                    if not messages:
                        print(f"  ✓ Channel {channel.name}: No messages to clone")
                        continue
                    
                    for msg in reversed(messages):
                        try:
                            files = []
                            
                            for attachment in msg.attachments:
                                try:
                                    files.append(await attachment.to_file())
                                except:
                                    pass
                            
                            # Send message with content and files
                            await target_channel.send(
                                content=msg.content or None,
                                files=files if files else None
                            )
                            
                            # Send embeds separately if they exist
                            for embed in msg.embeds:
                                try:
                                    await target_channel.send(embed=embed)
                                except Exception as e:
                                    pass
                            
                            total_messages += 1
                        except Exception as e:
                            print(f"    ✗ Message failed: {str(e)}")
                    
                    print(f"  ✓ Channel {channel.name}: {len(messages)} messages cloned")
                except Exception as e:
                    print(f"  ✗ Channel {channel.name}: {str(e)}")
            
            print(f"[MESSAGES] Total: {total_messages} messages cloned")
        except Exception as e:
            print(f"[MESSAGES ERROR] {e}")
    
    async def update_channel_permissions(self, source_guild, target_guild):
        try:
            print("[PERMISSIONS] Updating channel permissions...")
            
            for source_channel in source_guild.channels:
                target_channel_id = self.channel_map.get(source_channel.id)
                if not target_channel_id:
                    continue
                
                try:
                    target_channel = target_guild.get_channel(target_channel_id)
                    if not target_channel:
                        continue
                    
                    for target_role in target_guild.roles:
                        source_role = discord.utils.find(
                            lambda r: r.name == target_role.name,
                            source_guild.roles
                        )
                        
                        if source_role:
                            source_overwrite = source_channel.overwrites_for(source_role)
                            if source_overwrite.pair() != (discord.PermissionOverwrite(), discord.PermissionOverwrite()):
                                try:
                                    await target_channel.set_permissions(
                                        target_role,
                                        allow=source_overwrite.allow,
                                        deny=source_overwrite.deny
                                    )
                                except Exception as e:
                                    print(f"    ✗ Failed to set permissions for role {target_role.name}: {str(e)}")
                    
                    print(f"  ✓ Permissions: {source_channel.name}")
                except Exception as e:
                    print(f"  ✗ Permissions for {source_channel.name}: {str(e)}")
        except Exception as e:
            print(f"[PERMISSIONS ERROR] {e}")
    
    async def forward_message(self, message):
        """Forward messages from source server to target server with all content"""
        if not self.config.get('sourceServerId') or not self.config.get('targetServerId'):
            return
        
        # Only forward if we're not the one sending the message (avoid loops)
        if message.author == self.client.user:
            return
        
        try:
            target_guild_id = int(self.config['targetServerId'])
            target_guild = self.client.get_guild(target_guild_id)
            
            if not target_guild:
                print("[FORWARD] Target guild not found")
                return
            
            target_channel_id = self.channel_map.get(message.channel.id)
            
            if not target_channel_id:
                # If channel hasn't been cloned, we can't forward
                return
            
            target_channel = target_guild.get_channel(target_channel_id)
            if not target_channel:
                return
            
            # Prepare files from attachments
            files = []
            for attachment in message.attachments:
                try:
                    files.append(await attachment.to_file())
                except Exception as e:
                    print(f"  ✗ Failed to download attachment {attachment.name}: {str(e)}")
            
            # Create embed with author and message content
            embed = discord.Embed(
                description=message.content if message.content else "(no text content)",
                color=discord.Color.blue()
            )
            embed.set_author(name=message.author.name, icon_url=message.author.avatar.url if message.author.avatar else None)
            embed.set_footer(text=f"Forwarded from {message.channel.name}")
            embed.timestamp = message.created_at
            
            embeds = [embed]
            
            # Add original embeds (max 10 per message)
            for original_embed in message.embeds[:9]:
                try:
                    embeds.append(original_embed)
                except Exception as e:
                    print(f"  ✗ Failed to add embed: {str(e)}")
            
            # Send the message with embeds and attachments
            await target_channel.send(
                embeds=embeds,
                files=files if files else None
            )
            
            print(f"[FORWARD] Message from {message.author.name} forwarded to {target_channel.name} (attachments: {len(files)}, embeds: {len(embeds)})")
        except Exception as e:
            print(f"[FORWARD ERROR] {e}")
    
    def run(self):
        try:
            self.client.run(self.config['token'])
        except Exception as e:
            print(f"Login failed: {e}")
            print("\n⚠ Make sure your token is valid in config.json")

if __name__ == "__main__":
    bot = DiscordSelfbot()
    bot.run()
