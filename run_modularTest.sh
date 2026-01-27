cd /etc/yum.repos.d/
rm -f pgdg-redhat-all.repo 
yum update -y

yum install sqlite-devel -y
yum groupinstall "Development tools" -y

cd /usr/src/Python-3.9.7
./configure
make && make altinstall

cd /usr/local/tomcat
rm -rf DMAP_Backend
#git clone -b "Developer" https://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@github.com/newtglobalgit/DMAP_Backend.git
git clone -b "NDMAP-4213" https://"$GIT_USER":"$GIT_PASS"@github.com/newtglobalgit/DMAP_Backend.git


cd DMAP_Backend

# sed -i 's/from SCT import RunSCT/#from SCT import RunSCT/g' ServiceImplementor.py
# sed -i 's/RunSCT.RunSCTCls()/#RunSCT.RunSCTCls()/g' ServiceImplementor.py

sed -i 's/psycopg2/#psycopg2/g' requirements.txt
sed -i 's/PyInstaller/#PyInstaller/g' requirements.txt

pip3.9 install pip==21.2.3
pip3.9 install --user apscheduler
pip3.9 install --user -r requirements.txt
pip3.9 install --user coverage
python3.9 -m pip install psycopg2-binary

export PYTHONPATH="${PYTHONPATH}:\usr\local\tomcat\DMAP_Backend"

rm -rf Resources/Parser.properties
mv Resources/Parser_Linux.properties Resources/Parser.properties

sed -i 's/PyInstaller/#PyInstaller/g' requirements.txt

pkill -9  Service
python3.9 ModularityTesting/ModularTest.py
