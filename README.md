# 🚀 RDP Server for Railway.app

## Quick Deploy to Railway

### Option 1: Deploy with Railway Button (Easiest)
[![Deploy on Railway](https://railway.app/button.svg)](https://railway.app/template/deploy)

### Option 2: Deploy from GitHub
1. Push this folder to a GitHub repository
2. Go to [Railway.app](https://railway.app)
3. Click "New Project" → "Deploy from GitHub repo"
4. Select your repository and this folder
5. Railway will auto-detect the configuration

### Option 3: Deploy with Railway CLI
```bash
# Install Railway CLI
npm install -g @railway/cli

# Login to Railway
railway login

# Initialize new project
railway init

# Deploy
railway up

# Get your URL
railway open
```

## 🔧 Configuration

The server is pre-configured with:
- **Optimized for Railway's infrastructure**
- **Permanent token persistence**
- **Auto-reconnection support**
- **Health checks at `/health`**
- **Statistics at `/stats`**

## 📊 Environment Variables (Optional)

You can set these in Railway dashboard:
- `PORT` - Automatically set by Railway
- `PYTHON_VERSION` - Set to 3.11.0 (configured)

## 🌐 After Deployment

1. **Get your Railway URL**:
   - Format: `https://your-app-name.up.railway.app`
   - Find it in Railway dashboard under "Settings" → "Domains"

2. **Update the client** with your new URL

3. **Test the connection**:
   - Visit `https://your-app.up.railway.app` - Should show "RDP Server Running on Railway.app"
   - Visit `https://your-app.up.railway.app/health` - Should show JSON health status

## 🎯 Features

- ✅ No worker timeout issues
- ✅ Better performance than Render.com
- ✅ Supports WebSockets natively
- ✅ Automatic SSL/HTTPS
- ✅ Global CDN
- ✅ Auto-scaling capabilities

## 🆘 Troubleshooting

If deployment fails:
1. Check Railway logs in dashboard
2. Ensure all files are in the repository
3. Verify Python version compatibility

## 📈 Monitoring

Railway provides built-in monitoring:
- CPU usage
- Memory usage
- Network traffic
- Request logs

Access via Railway dashboard → Metrics