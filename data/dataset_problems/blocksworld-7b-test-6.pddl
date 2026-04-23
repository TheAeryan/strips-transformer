

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(ontable b3)
(ontable b4)
(ontable b5)
(on b6 b2)
(on b7 b6)
(clear b1)
(clear b3)
(clear b4)
(clear b5)
(clear b7)
)

(:goal
(and
(on b2 b6)
(on b5 b1)
(on b7 b4))
)
)


