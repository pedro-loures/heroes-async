#include "modManager/cmodlistview_moc.h"
#include "modManager/cdownloadmanager_moc.h"
#include "../lib/filesystem/CZipLoader.h"
#include "../vcmiqt/launcherdirs.h"

// VCMI removes its working archive after installation. Never pass the player's file directly.
static bool importZip(MainWindow & window, const QString & source, bool hota)
{
    const auto name = QFileInfo(source).completeBaseName().toLower();
    auto id = name;
    id.remove(QRegularExpression("(-vcmi-.*|-main|-[0-9a-f]{40})$"));
    if(id == "horn-of-the-abyss" || id.startsWith("horn-of-the-abyss-") || id.startsWith("hota-"))
        id = "hota";
    if((hota && id != "hota") || !QRegularExpression("^[a-z0-9][a-z0-9_-]*$").match(id).hasMatch() || id == "vcmi")
        return false;
    QTemporaryDir tmp(CLauncherDirs::downloadsPath()+"/import-XXXXXX");
    const auto archive = tmp.filePath(id + ".zip");
    if(!tmp.isValid() || !QFile::copy(source,archive))
        return false;
    QString wrapper;
    try {
        ZipArchive zip(qstringToPath(archive));
        QString root;
        bool manifest=false;
        for(const auto & raw:zip.listFiles())
        {
            const auto path=QString::fromStdString(raw);
            const auto parts=path.split('/');
            if(parts.contains("..") || parts.contains(".") || path.contains(':') || path.contains('\\') || parts.first().isEmpty())
                return false;
            if(root.isEmpty())root=parts.first();
            if(root!=parts.first())return false;
            if(path==root+"/mod.json")manifest=true;
            if(path==root+"/"+id+"/mod.json"){
                manifest=true;
                wrapper=root;
            }
        }
        if(!manifest || QDir(CLauncherDirs::modsPath()+"/"+root).exists() || QDir(CLauncherDirs::modsPath()+"/"+id).exists())
            return false;
    } catch(const std::exception &){return false;}
    window.getModView()->installFiles({archive});
    // VCMI may leave an empty wrapper after moving a nested GitHub release.
    // Only remove a newly created, empty directory for this exact package ID.
    if(wrapper.startsWith(id+"-") && QRegularExpression("^[0-9a-f]{40}$").match(wrapper.mid(id.size()+1)).hasMatch())
        QDir(CLauncherDirs::modsPath()).rmdir(wrapper);
    return QFileInfo::exists(CLauncherDirs::modsPath()+"/"+id+"/mod.json");
}

// Audited VCMI 1.7 releases. Each archive contains only the listed JSON files.
// Setup can select these IDs, never supply a URL, archive path or digest.
struct ReviewedMod
{
    QString id, title, version;
    int bytes;
    QString url;
    QByteArray digest;
    QStringList conflicts;
    QMap<QString,QByteArray> files;
};
// GENERATED_VERIFIED_MODS

static bool verifiedFiles(const QString & folder, const ReviewedMod & mod)
{
    const auto & expected=mod.files;
    QDirIterator it(folder,QDir::Files|QDir::Hidden|QDir::NoDotAndDotDot,QDirIterator::Subdirectories);
    int count=0;
    while(it.hasNext()){
        QFile f(it.next());
        const auto key=QDir(folder).relativeFilePath(f.fileName());
        if(!expected.contains(key) || it.fileInfo().isSymLink() || !f.open(QIODevice::ReadOnly) || f.size()>reviewedFileLimit ||
           QCryptographicHash::hash(f.readAll(),QCryptographicHash::Sha256).toHex()!=expected.value(key))return false;
        ++count;
    }
    return count==expected.size();
}

static int installReviewed(MainWindow & window,bool test,const ReviewedMod & mod)
{
    const auto fail=[test,&mod](int code,const QString & text){
        if(!test)QMessageBox::warning(nullptr,mod.title,text);
        return code;
    };
    const QDir mods(CLauncherDirs::modsPath());
    if(mods.exists(mod.id))
        return verifiedFiles(mods.filePath(mod.id),mod) ? 0 :
            fail(21,"A different copy of "+mod.title+" is installed. It has been kept. Review it in the VCMI manager.");
    for(const auto & conflict:mod.conflicts)
        if(mods.exists(conflict))
            return fail(22,conflict+" conflicts with "+mod.title+". Review your mods in the VCMI manager first.");
    QTemporaryDir work(CLauncherDirs::downloadsPath()+"/verified-XXXXXX");
    if(!work.isValid())return fail(23,"Check available disk space and try again.");
    const auto archive=work.filePath(mod.id+".zip");
    const QUrl url(mod.url);
    QProgressDialog progress("Downloading "+mod.title+"...","Cancel",0,mod.bytes);
    progress.setWindowTitle("Heroes Async | Mods");
    progress.setMinimumDuration(0);
    progress.setAutoClose(false);
    progress.setAutoReset(false);
    if(!test)progress.show();
    for(int attempt=0;attempt<3;++attempt){
        bool received=false;
        {
            CDownloadManager transfer;
            QEventLoop wait;
            QTimer timeout;
            timeout.setSingleShot(true);
            QObject::connect(&timeout,&QTimer::timeout,&wait,&QEventLoop::quit);
            QObject::connect(&progress,&QProgressDialog::canceled,&wait,&QEventLoop::quit);
            QObject::connect(&transfer,&CDownloadManager::downloadProgress,&wait,[&](qint64 done,qint64 total){
                if(done>mod.bytes || total>mod.bytes)wait.quit();
                else if(!test)progress.setValue(static_cast<int>(done));
            });
            QObject::connect(&transfer,&CDownloadManager::finished,&wait,[&](QStringList saved,QStringList failed,QStringList){
                received=failed.empty() && saved.size()==1;
                wait.quit();
            });
            if(attempt)progress.setLabelText("Retrying "+mod.title+" download...");
            timeout.start(20000);
            transfer.downloadFile(url,QDir(CLauncherDirs::downloadsPath()).relativeFilePath(archive),mod.bytes);
            wait.exec();
        }
        if(progress.wasCanceled())return 24;
        if(received){
            QFile file(archive);
            if(!file.open(QIODevice::ReadOnly) || file.size()!=mod.bytes ||
               QCryptographicHash::hash(file.readAll(),QCryptographicHash::Sha256).toHex()!=mod.digest)
                return fail(25,"The "+mod.title+" download did not match the verified release. Nothing was installed.");
            file.close();
            progress.setLabelText("Installing "+mod.title+"...");
            progress.setCancelButton(nullptr);
            if(!importZip(window,archive,false) || !verifiedFiles(mods.filePath(mod.id),mod))
                return fail(26,mod.title+" could not be verified after installation. Review your mods in the VCMI manager.");
            return 0;
        }
        if(attempt<2){
            QEventLoop pause;
            QTimer::singleShot(1000*(attempt+1),&pause,&QEventLoop::quit);
            pause.exec();
            if(progress.wasCanceled())return 24;
        }
    }
    return fail(27,"Could not download "+mod.title+". Check your connection and try again later.");
}

__attribute__((used)) static const char modVerifyVersion[]="HA-mod-verify-v2";

int main(int argc,char ** argv)
{
    QApplication::setAttribute(Qt::AA_EnableHighDpiScaling);
    QApplication app(argc,argv);
    const bool test=app.arguments().contains("--check");
    const auto base=qEnvironmentVariable("LOCALAPPDATA");
    if(!QDir::isAbsolutePath(base))return 2;
    const int verifyIndex=app.arguments().indexOf("--verify-profile");
    const bool verify=verifyIndex>0;
    if(verify && (verifyIndex+1>=app.arguments().size() || !QDir::isAbsolutePath(app.arguments().at(verifyIndex+1))))return 30;
    const QString profile=verify ? app.arguments().at(verifyIndex+1) : QDir(base).filePath("HeroesAsync/ModManager/vcmi-1.7.5");
    if(!QDir().mkpath(profile+"/config") || !QDir().mkpath(profile+"/cache/downloads"))return 3;
    QLockFile lock(profile+"/manager.lock");
    if(!lock.tryLock(0)){
        QMessageBox::information(nullptr,"Heroes Async","Mods is already open. Return to that window to continue.");
        return 4;
    }
    _wputenv_s(L"HEROES_PROFILE",profile.toStdWString().c_str());
    if(QDir(pathToQString(VCMIDirs::get().userDataPath()))!=QDir(profile))return 5;
    QSaveFile prefs(profile+"/config/settings.json");
    if(!prefs.open(QIODevice::WriteOnly))return 6;
    prefs.write(R"({"launcher":{"setupCompleted":true,"updateOnStartup":false,"autoCheckRepositories":false,"defaultRepositoryEnabled":true,"extraRepositoryEnabled":false}})");
    if(!prefs.commit())return 7;
    launcher::prepare();
    MainWindow window;
    window.setAcceptDrops(false);
    window.switchToModsTab();
    window.findChild<QWidget*>("sidePanel")->hide();
    window.setWindowTitle("Heroes Async | VCMI Mods");
    auto view=window.getModView();
    auto refresh=view->findChild<QPushButton*>("refreshButton");
    refresh->setText("Browse VCMI catalog");
    auto tools=window.addToolBar("Mods");
    tools->setMovable(false);
    auto pick=[&](bool hota){
        QString file=QFileDialog::getOpenFileName(&window,hota ? "Choose your VCMI HotA ZIP" : "Choose a VCMI mod ZIP",
            QStandardPaths::writableLocation(QStandardPaths::DownloadLocation),"VCMI mod (*.zip)");
        if(file.isEmpty())return;
        if(!importZip(window,file,hota))
            QMessageBox::warning(&window,"Could not install","Choose a VCMI mod ZIP with its original name. For HotA, use the VCMI expansion, not the original Windows installer. If already installed, manage it in the list below.");
    };
    tools->addAction("Install HotA from ZIP",[&](){pick(true);})->setObjectName("importHotA");
    tools->addSeparator();
    tools->addAction("Install another mod from ZIP",[&](){pick(false);})->setObjectName("importMod");
    const auto original=QCoreApplication::applicationDirPath()+"/HeroesAsyncMods.exe";
    if(QFile::exists(original)){
        tools->addSeparator();
        tools->addAction("Original Windows game",[original](){QProcess::startDetached(original,QStringList{});});
    }
    window.statusBar()->showMessage("Browse and install catalog mods here. Mods stay separate from your Heroes Async matches.");
    if(verify){
        QStringList active;
        for(const auto & argument:app.arguments().mid(verifyIndex+2)){
            const bool optional=argument.startsWith("?");
            const auto id=optional ? argument.mid(1) : argument;
            const bool enabled=view->isModEnabled(id);
            if(!optional && !enabled)return 31;
            if(enabled)active.push_back(id);
        }
        QSaveFile report(profile+"/resolved-mods.txt");
        if(!report.open(QIODevice::WriteOnly))return 32;
        report.write(active.join("\n").toUtf8());
        if(!report.commit())return 33;
        return 0;
    }
    for(const auto & arg:app.arguments().mid(1)){
        if(!arg.startsWith("--install-"))continue;
        for(const auto & mod:reviewedMods){
            if(arg!="--install-"+mod.id)continue;
            const auto result=installReviewed(window,test,mod);
            if(!test && result==0)QMessageBox::information(nullptr,"Heroes Async",mod.title+" "+mod.version+" is installed in the separate VCMI profile. Existing games are unchanged.");
            return result;
        }
        return 28; // Not a reviewed release.
    }
    if(test){
        if(app.arguments().size()==3 && !importZip(window,app.arguments().last(),false))return 8;
        return view->isHidden() ? 9 : 0;
    }
    window.show();
    if(app.arguments().contains("--hota"))
        QTimer::singleShot(0,&window,[&](){ view->findChild<QPushButton*>("refreshButton")->click(); });
    return app.exec();
}

