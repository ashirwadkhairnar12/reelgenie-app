# Test it works first
streamlit run app.py

# Then deploy permanently
sudo cp deploy/reelgenie.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable reelgenie
sudo systemctl start reelgenie

# Set up Nginx + SSL
sudo cp deploy/nginx.conf /etc/nginx/sites-available/reelgenie
sudo ln -s /etc/nginx/sites-available/reelgenie /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
#sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com
