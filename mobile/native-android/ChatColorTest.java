package eu.vcmi.vcmi;
public class ChatColorTest {
    public static void main(String[] args) {
        int[] expected={0xffff9285,0xff86bcff,0xffedc797,0xff88df9a,
                        0xffffaf64,0xffde9aff,0xff5de2d9,0xffffacd1};
        for (int seat=-1;seat<=8;seat++) {
            int color=seat<0 || seat>=8 ? 0xffffdc80 : expected[seat];
            if (HeroesSetup.chatColor(seat)!=color) throw new AssertionError("seat "+seat);
        }
        System.out.println("PASS all eight chat colors and two unknown seats");
    }
}
